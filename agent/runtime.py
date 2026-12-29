import json
import logging
import math
import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

from cache import Cache
from emergency import EMERGENCY_CALL_SECONDS, is_emergency_process
from filters.domains import registrable_domain
from filters.notices import EVENT_FIELDS, EVENT_TYPES
from screen_time import tick
from sync import Remote, RemoteError, verify, verify_command

TRAY_START_SECONDS = 120  # chờ biểu tượng khay lúc mới bật; phải dài hơn ICON_WAIT_SECONDS của tray
TRAY_REOPEN_SECONDS = 4  # mất biểu tượng khay chừng này thì nhờ Windows mở lại, mỗi lần cách nhau 5 giây
TRAY_LOST_SECONDS = 15    # đã kết nối rồi mới mất; đủ dài để không dừng nhầm lúc chuyển tài khoản Windows
VN_TZ = timezone(timedelta(hours=7))
RETENTION_SECONDS = 90 * 86400


class Agent:
    def __init__(self, folder, config):
        self.cache = Cache(folder / "state.sqlite")
        self.config = config
        self.remote = Remote(config["server"], folder / "server.pem")
        self.last = None
        self.locked = False
        self.seen = 0
        self.next_reopen = 0
        self.clock_alert = False
        self.call_since = None  # lúc bắt đầu hoãn khóa cho cuộc gọi khẩn cấp
        self.anchor = max(time.time(), self.cache.get("clock", 0))
        self.start = time.monotonic()
        self.next_prune = 0
        self.stop = threading.Event()
        self.filters = None
        self.network_lock = threading.RLock()
        self.command_online = threading.Event()  # kênh WSS nhận lệnh khẩn đang mở
        self.prune_local()

    def now(self):
        return self.anchor + time.monotonic() - self.start

    def event(self, kind, policy, subject="", duration=0):
        # Chỉ tạo dữ liệu theo lược đồ F3, kể cả khi nguồn là bộ lọc.
        if not isinstance(kind, str) or kind not in EVENT_TYPES or not isinstance(subject, str) or len(subject) > 180:
            return
        if any(c in "/\\?#@:*\"<>|" or ord(c) < 32 for c in subject):
            return
        if type(duration) not in (int, float) or not 0 <= duration < math.inf:
            return
        if not isinstance(policy.get("id"), str) or not 1 <= len(policy["id"]) <= 64:
            return
        if kind in ("blocked_domain", "domain_query"):
            if not subject.rstrip(".") or any(c.isspace() for c in subject):
                return
            subject = registrable_domain(subject)
        elif kind in ("app_start", "app_stop", "blocked_app"):
            if not subject or (" " in subject and not subject.lower().endswith(".exe")):
                return
        else:
            subject = ""
        c = self.config
        self.cache.queue(
            "events",
            dict(
                ts=datetime.fromtimestamp(self.now(), timezone.utc).isoformat(),
                device_id=c["device_id"],
                child_id=c["child_id"],
                type=kind,
                subject=subject,
                duration_sec=duration,
                policy_id=policy["id"],
            ),
        )

    def visible(self):
        return bool(self.seen and time.monotonic() - self.seen <= 5 and not self.stop.is_set())

    def tray_lost(self, started):
        """Không còn biểu tượng khay thì service phải tự dừng (F5). Lúc mới bật được chờ lâu hơn."""
        return time.monotonic() - (self.seen or started) > (TRAY_LOST_SECONDS if self.seen else TRAY_START_SECONDS)

    def tray_needs_reopen(self):
        """Khay đang chạy mà biến mất (trẻ tắt trong Task Manager, hoặc bị lỗi): thử mở lại trước khi service dừng."""
        now = time.monotonic()
        if not self.seen or now - self.seen < TRAY_REOPEN_SECONDS or now < self.next_reopen:
            return False
        self.next_reopen = now + 5
        return True

    def _effective_policy_dict(self):
        """Trả về (policy_dict, is_expired). Đồng nhất fallback về default_policy() (F1)."""
        from filters.policy import default_policy

        envelope = self.cache.get("policy")
        if envelope:
            try:
                p = verify(envelope, self.config["hmac_key"])
                if self.now() <= p["expires_at"]:
                    return p, False
            except (ValueError, KeyError, TypeError):
                # Bản lưu trên máy bị sửa: bỏ đi, dùng mặc định an toàn và tải lại ở nhịp sau
                logging.error("Cached policy failed verification; dropped")
                with self.cache.transaction():
                    self.cache.db.execute("DELETE FROM kv WHERE k='policy'")
        fallback = default_policy()
        fallback.server_host = self.remote.url.hostname
        d = fallback.to_dict()
        d.setdefault("id", d.get("policy_id", "default"))
        d.setdefault("weekday_minutes", 120)
        d.setdefault("weekend_minutes", 180)
        d.setdefault("slots", ["1" * 48] * 7)
        d.setdefault("reason", "Quy định đã hết hạn — áp dụng quy định mặc định an toàn.")
        d.setdefault("author", "hệ thống")
        d["expired_fallback"] = True
        return d, True

    def filter_policy(self):
        from filters.policy import FilterPolicy

        p, _ = self._effective_policy_dict()
        # API dùng id, bộ lọc dùng policy_id. Giữ đúng luật và đường tới server
        # sau khi thay thế chính sách mặc định bằng bản đã ký.
        return FilterPolicy.from_dict({**p, "policy_id": p["id"], "server_host": self.remote.url.hostname})

    def filter_event(self, payload):
        if not self.visible() or not isinstance(payload, dict) or payload.keys() != set(EVENT_FIELDS):
            return
        with self.cache.transaction():
            self.event(payload["type"], {"id": payload["policy_id"]}, payload["subject"], payload["duration_sec"])

    def remember_block(self, subject, reason, author):
        block = {"reason": reason, "author": author, "subject": subject}
        self.cache.put("block", block)
        self.cache.put("last_block", block)
        self.cache.put("block_at", self.now())

    def filter_notice(self, notice):
        if not self.visible():
            return
        with self.cache.transaction():
            self.remember_block(notice.subject, notice.reason, notice.rule_owner)

    def app_usage(self, packet, p, elapsed):
        # The tray supplies only the foreground executable basename, never a title or path.
        name = packet.get("app", "")
        if (
            not isinstance(name, str)
            or len(name) > 100
            or any(c in name for c in "/\\?#@:")
            or any(ord(c) < 32 for c in name)
        ):
            name = ""
        if packet["locked"] or float(packet["idle"]) >= 300:
            name = ""
        previous = self.cache.get("foreground", {"name": "", "seconds": 0.0})
        active = 0 if packet["locked"] else max(0, elapsed - max(0, float(packet["idle"]) - 300))
        if previous["name"]:
            previous["seconds"] += active
            if previous["name"] != name or previous["seconds"] >= 60:
                self.event("app_stop", p, previous["name"], round(previous["seconds"], 3))
                previous = {"name": "", "seconds": 0.0}
        if name and not previous["name"]:
            self.event("app_start", p, name)
            previous = {"name": name, "seconds": 0.0}
        self.cache.put("foreground", previous)

    def report_block(self, kind, subject, author, reason):
        """TV2 calls this after enforcing a rule; subject is an app name or base domain."""
        if kind not in ("blocked_app", "blocked_domain") or not subject or any(c in subject for c in "/\\?#"):
            raise ValueError("Expected an app name or base domain")
        if not self.seen or time.monotonic() - self.seen > 5:
            return
        with self.cache.transaction():
            policy, _ = self._effective_policy_dict()
            self.event(kind, policy, subject)
            self.remember_block(subject, reason, author)

    def desktop(self, packet):
        idle = float(packet["idle"])
        if not math.isfinite(idle) or idle < 0 or type(packet["locked"]) is not bool:
            raise ValueError("Invalid desktop status")
        with self.cache.transaction():
            now = time.monotonic()
            # "extra_time" là tên cũ của "more_time" (docs/PROTOCOL.md)
            if packet.get("request") in ("more_time", "extra_time", "wrong_block"):
                key = str(uuid.UUID(str(packet["request_id"])))
                kind = "wrong_block" if packet["request"] == "wrong_block" else "more_time"
                # Cửa sổ báo chặn gửi kèm đúng mục ghi trong đó; thiếu hoặc sai dạng thì lấy mục bị chặn gần nhất
                subject = ""
                if kind == "wrong_block":
                    subject = packet.get("subject")
                    if not isinstance(subject, str) or not re.fullmatch(r"[^\\/?#:*\"<>|\x00-\x1f]{1,180}", subject):
                        subject = self.cache.get("last_block", {}).get("subject", "")
                # Đang mất mạng mà bấm nhiều lần thì chỉ giữ một yêu cầu
                duplicate = any((r["type"], r["subject"]) == (kind, subject) for _, _, r in self.cache.batch("requests"))
                if not duplicate:
                    self.cache.db.execute(
                        "INSERT OR IGNORE INTO queue VALUES (?,?,?)",
                        (
                            key,
                            "requests",
                            json.dumps(
                                {
                                    "type": kind,
                                    "child_id": self.config["child_id"],
                                    "subject": subject,
                                    "ts": datetime.fromtimestamp(self.now(), timezone.utc).isoformat(),
                                }
                            ),
                        ),
                    )

            p, expired = self._effective_policy_dict()
            clock = self.now()
            state = self.cache.get("usage", {})
            elapsed = 0 if self.last is None or self.locked else min(5, now - self.last)
            result = tick(
                p,
                state,
                datetime.fromtimestamp(clock, VN_TZ),
                elapsed,
                idle,
                bool(packet["locked"]),
            )
            self.cache.put("usage", state)
            self.app_usage(packet, p, elapsed)
            if elapsed > 0:
                for threshold in result["warnings"]:
                    self.event("quota_warning", p, duration=threshold)
            if packet.get("lock_applied"):
                self.event("locked", p)

            # NT6: cho thời gian quay số. Khay còn kiểm tra cuộc gọi đang diễn ra
            # ngay trước khi khóa, độc lập với cửa sổ trước và giới hạn quay số.
            if not result["reason"]:
                self.call_since = None
            elif result["lock"] and is_emergency_process(packet.get("app", "")):
                if self.call_since is None:
                    self.call_since = now
                if now - self.call_since < EMERGENCY_CALL_SECONDS:
                    result["lock"] = False

            # Máy vừa cài, chưa tải được quy tắc lần nào: vẫn dùng mặc định an toàn nhưng không báo "hết hạn"
            if expired and self.cache.get("policy") and not result["reason"]:
                result["reason"] = "Quy định đã hết hạn — áp dụng quy định mặc định an toàn."
                result["author"] = "hệ thống"

            self.seen = self.last = now
            self.locked = packet["locked"]
            skew = int(time.time() - self.now())  # âm: đồng hồ máy bị chỉnh lùi
            if abs(skew) > 120 and not self.clock_alert:
                logging.warning("Local clock differs from reference by %d seconds", skew)
                self.cache.put("clock_alert_seconds", skew)  # gửi ở nhịp heartbeat sau, mất mạng thì giữ lại
            self.clock_alert = abs(skew) > 120
            self.cache.put("clock", self.now())
            block = self.cache.get("block")
            if block and not result["reason"]:
                result.update(block)
                self.cache.put("block", None)
            result["report"] = self.cache.get("child_view", {})
            result["online"] = self.cache.get("online", False)
            # Để tray biết yêu cầu nào đang chờ gửi, và thứ gì bị chặn gần nhất để báo nhầm
            result["queued"] = [[r["type"], r["subject"]] for _, _, r in self.cache.batch("requests")]
            result["block_detail"] = self.cache.get("last_block", {})
            result["last_block"] = result["block_detail"].get("subject", "")
            return result

    def apply_command(self, command):
        with self.cache.transaction():
            op = command["type"]
            if op not in ("lock", "unlock", "add_15", "add_time", "erase"):
                raise ValueError("Unknown command")
            generation = self.cache.get("generation", 0)
            if command.get("generation", generation) < generation:
                return  # Lệnh cũ tới muộn sau khi dữ liệu đã bị xóa.
            if not self.cache.db.execute(
                "INSERT OR IGNORE INTO commands VALUES (?)", (command["id"],)
            ).rowcount:
                return
            if op == "erase":
                self.cache.put("generation", command.get("generation", self.cache.get("generation", 0)))
                self.cache.db.execute("DELETE FROM queue")
                self.cache.db.execute(
                    "DELETE FROM kv WHERE k IN ('usage','child_view','child_view_at','block','last_block','block_at','foreground')"
                )
                self.last = None
                return
            state = self.cache.get("usage", {})
            # Lệnh có thể đến trước gói trạng thái đầu tiên của ngày mới.
            day = datetime.fromtimestamp(self.now(), VN_TZ).date().isoformat()
            if day > state.get("day", ""):
                state = dict(day=day, used=0, bonus=0, warned=[], forced=state.get("forced", False))
            if op in ("add_15", "add_time"):
                state["bonus"] += 900
                state["warned"] = []
                envelope = self.cache.get("policy")
                if envelope:
                    self.event("override_granted", verify(envelope, self.config["hmac_key"]), duration=900)
            else:
                state["forced"] = op == "lock"
            self.cache.put("usage", state)

    def prune_local(self):
        """Dọn cả khi offline, tránh quét toàn bộ hàng đợi sau mỗi lần gửi."""
        now = time.monotonic()
        if now >= self.next_prune:
            with self.cache.transaction():
                self.cache.prune(self.now() - RETENTION_SECONDS)
            self.next_prune = now + 3600

    def heartbeat(self):
        self.prune_local()
        c = self.config
        token = self.cache.get("access")
        if not token or self.now() >= token["expires"]:
            auth = self.remote.call(
                "/auth/refresh",
                {"device_id": c["device_id"], "refresh_token": self.cache.get("refresh", c["refresh_token"])},
            )
            token = {"value": auth["access_token"], "expires": self.now() + auth.get("expires_in", 900) - 30}
            with self.cache.transaction():
                self.cache.put("access", token)
                if auth.get("refresh_token"):
                    self.cache.put("refresh", auth["refresh_token"])
        access = token["value"]
        old = self.cache.get("policy", {}).get("policy", {}).get("version", 0)
        skew = self.cache.get("clock_alert_seconds", 0)
        # Không ghép số giây cũ với generation mới nếu WSS vừa nhận lệnh xóa.
        with self.cache.lock:
            used_seconds = self.cache.get("usage", {}).get("used", 0)
            usage_generation = self.cache.get("generation", 0)
        reply = self.remote.call(
            "/heartbeat",
            {
                "device_id": c["device_id"],
                "policy_version": old,
                "used_seconds": used_seconds,
                "generation": usage_generation,
                "status": "visible",
                "clock_skew_seconds": skew,
            },
            access,
        )
        with self.cache.transaction():
            if skew:
                self.cache.put("clock_alert_seconds", 0)
            if "server_time" in reply:
                self.anchor, self.start = float(reply["server_time"]), time.monotonic()
                self.cache.put("clock", self.now())
            # WSS có thể vừa xóa cache trong khi heartbeat cũ đang trên đường về.
            generation = self.cache.get("generation", 0)
            if reply.get("generation", generation) == generation:
                self.cache.put("child_view", reply.get("child_view", {}))
                self.cache.put("child_view_at", self.now())
        if reply["policy_version"] > old or (
            self.cache.get("policy", {}).get("policy", {}).get("expires_at", 0) < self.now() + 43200
        ):
            envelope = self.remote.call("/policy", token=access)
            policy = verify(envelope, c["hmac_key"])
            if policy["version"] != reply["policy_version"] or not isinstance(
                policy["expires_at"], (int, float)
            ):
                raise ValueError("Policy version or expiry is invalid")
            with self.cache.transaction():
                self.cache.put("policy", envelope)
        for cmd in reply.get("commands", []):
            verify_command(cmd, c["hmac_key"])
            with self.network_lock:
                self.apply_command(cmd)
            self.remote.call("/commands/ack", {"ack": cmd["id"]}, access)
        with self.network_lock:
            generation = self.cache.get("generation", 0)
            if reply.get("generation", generation) != generation:
                raise ValueError("Waiting for erase command")
            # Yêu cầu của trẻ gửi trước, để sự kiện tồn đọng không làm trẻ phải chờ
            cutoff = self.now() - RETENTION_SECONDS
            batches = [(kind, self.cache.upload_batch(kind, cutoff)) for kind in ("requests", "events")]
        for kind, batch in batches:
            items = [{"id": key, "data": body} for key, _, body in batch]
            self._upload(kind, items, generation, access, [30])

    def _upload(self, kind, items, generation, access, budget):
        """Gửi một lô. Lô bị từ chối 422 thì chia đôi để tìm đúng mục hỏng và chỉ bỏ mục đó.

        Trước đây một mục không hợp lệ làm cả hàng đợi bị gửi lại mãi. ``budget`` giới hạn số lần
        gọi mỗi nhịp để không chạm giới hạn tần suất của server; phần còn lại gửi ở nhịp sau.
        """
        if not items or budget[0] <= 0:
            return
        budget[0] -= 1
        try:
            receipt = self.remote.call("/" + kind, {"items": items, "generation": generation}, access)
        except RemoteError as exc:
            if exc.status != 422:
                raise
            if len(items) == 1:
                logging.error("Server rejected one %s item (type %s); dropped", kind, items[0]["data"].get("type"))
                self.cache.ack(items[0]["id"])
                return
            middle = len(items) // 2
            self._upload(kind, items[:middle], generation, access, budget)
            self._upload(kind, items[middle:], generation, access, budget)
            return
        accepted = set(receipt.get("accepted_ids", []))
        for item in items:
            if item["id"] in accepted:
                self.cache.ack(item["id"])

    def network_loop(self):
        while not self.stop.is_set():
            if not self.seen:
                self.stop.wait(0.5)
                continue
            try:
                self.heartbeat()
                ok = True
            except (OSError, ValueError, KeyError, TypeError) as exc:
                if isinstance(exc, RemoteError) and exc.status == 401:
                    with self.cache.transaction():
                        self.cache.put("access", None)
                logging.warning("Heartbeat: %s", type(exc).__name__)
                ok = False
            with self.cache.transaction():
                self.cache.put("online", ok)
            self.stop.wait(10 if ok else 5)

    def command_loop(self):
        from websockets.sync.client import connect
        from websockets.exceptions import WebSocketException

        while not self.stop.is_set():
            token = self.cache.get("access")
            if self.seen and token:
                try:
                    with connect(
                        "wss://" + self.remote.url.netloc + "/commands",
                        ssl=self.remote.context,
                        proxy=None,
                        open_timeout=4,
                        close_timeout=1,
                    ) as ws:
                        self.remote.check_peer(ws.socket)
                        ws.send(json.dumps({"access_token": token["value"]}))
                        self.command_online.set()
                        while not self.stop.is_set():
                            try:
                                command = json.loads(ws.recv(timeout=1))
                            except TimeoutError:
                                continue
                            verify_command(command, self.config["hmac_key"])
                            with self.network_lock:
                                self.apply_command(command)
                            ws.send(json.dumps({"ack": command["id"]}))
                except (OSError, WebSocketException, ValueError, KeyError, TypeError):
                    pass
                finally:
                    self.command_online.clear()
            self.stop.wait(2)

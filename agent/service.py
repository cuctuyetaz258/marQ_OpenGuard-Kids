"""SCM entry point and authenticated, JSON-only desktop IPC."""
import json
import logging
import os
import subprocess
import sys
import threading
import time
from multiprocessing.connection import Listener
from pathlib import Path

import win32service
import win32serviceutil

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runtime import Agent
from emergency import PhoneCallGuard
from filter_runtime import FilterRuntime
from device_identity import load_identity
from desktop_ipc import accept

ROOT = Path(os.environ["ProgramData"]) / "OpenGuardKids"
ADDRESS = ("127.0.0.1", 49723)


def reopen_tray():
    """Chạy lại tác vụ do register_tray.ps1 tạo: khay mở trong phiên của trẻ, bằng quyền của trẻ.

    Trẻ đã đăng xuất thì Windows từ chối, và service tự dừng như bình thường.
    """
    subprocess.Popen(
        [str(Path(os.environ["SystemRoot"]) / "System32" / "schtasks.exe"), "/run", "/tn", "OpenGuardKidsVisibleTray"],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


class KidsService(win32serviceutil.ServiceFramework):
    _svc_name_ = "OpenGuardKids"
    _svc_display_name_ = "OpenGuard Kids"

    def SvcStop(self):
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        self.halt.set()

    def SvcDoRun(self):
        self.halt = threading.Event()
        private = ROOT / "private"
        config = load_identity(private/"device.dpapi") if (private/"device.dpapi").exists() else json.loads((private/"device.json").read_text())
        agent = Agent(ROOT / "private", config)
        session0_calls = PhoneCallGuard(defer_on_unknown=False)
        session0_calls.start()

        def serve():
            from multiprocessing import AuthenticationError
            key = bytes.fromhex(config["ipc_key"])
            with Listener(ADDRESS) as listener:
                while not self.halt.is_set():
                    try:
                        with accept(listener, key) as peer:
                            msg = json.loads(peer.recv_bytes(4096))
                            if not isinstance(msg, dict):
                                continue
                            reply = agent.desktop(msg)
                            if reply.get("lock") and session0_calls.defer_lock(msg.get("app", ""), time.monotonic()):
                                reply["lock"] = False
                                reply["reason"] = "Máy sẽ chờ em gọi điện xong rồi mới khóa."
                                reply["author"] = "OpenGuard Kids"
                            elif not reply.get("lock"):
                                session0_calls.clear_if_idle()
                            peer.send_bytes(json.dumps(reply, ensure_ascii=False).encode())
                    except (ValueError, KeyError, TypeError, OverflowError, OSError, EOFError, AuthenticationError):
                        continue

        workers = [threading.Thread(target=f, daemon=True) for f in (serve,agent.network_loop,agent.command_loop)]
        for worker in workers:
            worker.start()
        started = time.monotonic()
        filters = FilterRuntime(agent,int(config.get('dns_port',15353)),config.get('lab_username'),
                                dry_run=not bool(config.get('enable_app_enforcement',False)))
        try:
            while not self.halt.wait(.5):
                if not workers[0].is_alive() or agent.tray_lost(started):
                    logging.warning("Stopping service: tray IPC unavailable")
                    break
                if agent.tray_needs_reopen():
                    try:
                        reopen_tray()
                    except OSError:
                        logging.warning("Unable to request tray restart")
                if config.get('enable_filters',False):
                    filters.update()
        finally:
            agent.stop.set()
            session0_calls.stop()
            filters.close()


if __name__ == "__main__":
    win32serviceutil.HandleCommandLine(KidsService)

"""Pure quota rules. Elapsed time is supplied by the monotonic clock."""
from datetime import date


def validate(policy):
    for field in ("weekday_minutes", "weekend_minutes"):
        if type(policy[field]) is not int or not 0 <= policy[field] <= 1440:
            raise ValueError(field)
    slots = policy["slots"]
    if len(slots) != 7 or any(len(row) != 48 or set(row) - {"0", "1"} for row in slots):
        raise ValueError("slots: seven strings of 48 binary digits required")
    for field in ("author", "reason", "id"):
        if not isinstance(policy[field], str) or not policy[field]:
            raise ValueError(field)
    if type(policy["version"]) is not int or policy["version"] < 1:
        raise ValueError("version")


def tick(policy, state, now, elapsed, idle, locked):
    day = now.date().isoformat()
    if day > state.get("day", ""):
        state.update(day=day, used=0.0, bonus=0, warned=[], forced=state.get("forced",False))
    weekday = date.fromisoformat(state["day"]).weekday()
    limit = policy["weekend_minutes" if weekday >= 5 else "weekday_minutes"] * 60 + state["bonus"]
    if not locked:
        state["used"] += max(0, elapsed - max(0, idle - 300))
    remaining = limit - state["used"]
    warnings = []
    for seconds in (600, 300, 60):
        if seconds <= limit and remaining <= seconds and seconds not in state["warned"]:
            warnings.append(seconds)
            state["warned"].append(seconds)
    slot = now.hour * 2 + now.minute // 30
    reason = ""
    if state["forced"]:
        reason = "Phụ huynh yêu cầu khóa máy."
    elif policy["slots"][weekday][slot] == "0":
        reason = "Đã ngoài khung giờ sử dụng."
    elif remaining <= -60:
        reason = "Đã hết thời gian lưu bài."
    elif remaining <= 0:
        if 0 not in state["warned"]:
            warnings.append(0)
            state["warned"].append(0)
    return dict(remaining=max(0, int(remaining)), grace=max(0, int(60 + remaining)) if remaining <= 0 else 0,
                warnings=warnings, reason=reason, author=policy["author"], lock=bool(reason) and not locked)

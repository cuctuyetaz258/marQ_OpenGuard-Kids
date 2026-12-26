"""API policy của OpenGuard Kids."""
import json
import re
import time
from fastapi import APIRouter, Request

from agent.screen_time import validate
from ..models import one, run
from ..security import sign

DAY = 86400


def build_router(db, vault, host, parent, owned, bearer, audit, clean, subject, app_or_domain, fail, dumps):
    router = APIRouter()

    @router.post("/parent/children/{child_id}/policy")
    def edit_policy(child_id: str, body: dict, req: Request):
        with db.transaction() as conn:
            p = parent(req, conn, True)
            child = owned(conn, p, child_id)
            old = json.loads(child["policy"])
            new = dict(old)
            allowed = {
                "weekday_minutes", "weekend_minutes", "slots", "category_actions",
                "blocked_domains", "allowed_domains", "blocked_apps", "allowed_apps",
                "safesearch", "block_doh", "reason",
            }
            if set(body) - allowed:
                fail(422, "Unknown field")
            new.update(body)
            new.update(version=old["version"] + 1, author=p["username"], set_by=p["username"])
            try:
                validate(new)
                clean(new["reason"], 250)
                if not isinstance(new["category_actions"], dict) or any(
                    v not in ("allow", "block") for v in new["category_actions"].values()
                ):
                    raise ValueError()
                for field in ("blocked_domains", "allowed_domains", "blocked_apps", "allowed_apps"):
                    if not isinstance(new[field], list) or len(new[field]) > 200:
                        raise ValueError()
                    for item in new[field]:
                        if isinstance(item, dict) and field.endswith("apps"):
                            app_or_domain(item.get("name", ""))
                            clean(item.get("label", ""), 100, True)
                            if item.get("sha256") and not re.fullmatch("[0-9a-fA-F]{64}", item["sha256"]):
                                raise ValueError()
                        else:
                            (app_or_domain if field.endswith("apps") else subject)(item)
                if any(type(new[k]) is not bool for k in ("safesearch", "block_doh")):
                    raise ValueError()
            except (ValueError, TypeError, KeyError):
                fail(422, "Invalid policy")
            new["category_actions"].pop("unknown", None)  # tên nhóm cũ, bộ lọc không dùng
            new["category_actions"].setdefault("uncategorized", "allow")
            new["category_actions"]["adult"] = "block"
            run(conn, "UPDATE children SET policy=? WHERE id=?", (dumps(new), child_id))
            audit(conn, child_id, p["username"], req, "policy", old, new)
            return new

    @router.get("/policy")
    def get_policy(req: Request):
        with db.transaction() as conn:
            d = bearer(req, conn)
            p = json.loads(one(conn, "SELECT policy FROM children WHERE id=?", (d["child_id"],))["policy"])
            p.update(expires_at=time.time() + 7 * DAY, server_host=host)
            signature = sign(p, vault.decrypt(d["key"], d["id"]))
            return {"policy": p, "signature": signature, "hmac": signature}

    return router
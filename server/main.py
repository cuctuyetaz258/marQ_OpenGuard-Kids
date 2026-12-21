"""OpenGuard Kids API and same-origin dashboard. Start with uvicorn server.main:create_app --factory."""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
import json
import os
from pathlib import Path
import re
import secrets
import time
import uuid

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from agent.filters.policy import default_policy
from agent.screen_time import validate
from .models import Database, one, rows, run
from .security import Vault, digest, token, password_hash, password_match, sign

DAY = 86400
EVENT_TYPES = {"app_start", "app_stop", "domain_query", "blocked_app", "blocked_domain",
               "quota_warning", "locked", "unlock_request", "override_granted"}
EVENT_FIELDS = {"ts", "device_id", "child_id", "type", "subject", "duration_sec", "policy_id"}
ROOT = Path(__file__).resolve().parents[1]

def uid(): return str(uuid.uuid4())
def dumps(obj): return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
def fail(status, message): raise HTTPException(status, message)
def timestamp(value): 
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None: raise ValueError()
        return dt.timestamp()
    except (ValueError, AttributeError, OverflowError):
        fail(422, "Invalid timestamp")

def clean(value, limit=100, empty=False):
    if not isinstance(value, str) or len(value)>limit or (not empty and not value.strip()) or any(ord(c)<32 for c in value):
        fail(422, "Invalid text")
    return value.strip()

def subject(value):
    s=clean(value, 253, True)
    if any(c in s for c in "/\\?#@:\r\n"): fail(422,"Only app name or domain, not URL or path")
    return s

def initial_policy(child_id, actor):
    policy = default_policy().to_dict()
    policy.update(id=uid(), child_id=child_id, author=actor, set_by=actor, reason="Quy định mặc định",
                  version=1, weekday_minutes=120, weekend_minutes=180, slots=["1"*48]*7)
    policy["policy_id"] = policy["id"]
    return policy

def create_app(db_path=None, master_key=None, server_host=None):
    db = Database(db_path or os.environ.get("OGK_DB", "openguard.sqlite"))
    key = master_key or os.environ.get("OGK_MASTER_KEY")
    if not key: raise RuntimeError("Set OGK_MASTER_KEY to 64 random hex characters")
    vault = Vault(key)
    host = server_host or os.environ.get("OGK_SERVER_HOST","localhost")
    def retention_job():
        with db.transaction() as conn:
            prune(conn)
    @asynccontextmanager
    async def lifespan(_app):
        async def loop():
            while True:
                await asyncio.to_thread(retention_job)
                await asyncio.sleep(3600)
        task=asyncio.create_task(loop())
        try:
            yield
        finally:
            task.cancel()
            try: await task
            except asyncio.CancelledError: pass

    app = FastAPI(title="OpenGuard Kids", docs_url=None, redoc_url=None,lifespan=lifespan)
    app.state.db = db

    def parent(req, conn, write=False):
        cookies = req.cookies
        session = one(conn,"SELECT s.*,p.username,p.role FROM sessions s JOIN parents p ON p.id=s.parent_id WHERE token=? AND expires>?",
                      (digest(cookies.get("ogk_session","")), time.time()))
        if not session: fail(401,"Sign in required")
        if write and (session["role"] != "parent" or not secrets.compare_digest(req.headers.get("X-CSRF-Token",""),session["csrf"])):
            fail(403,"CSRF or permission denied")
        return session

    def owned(conn, p, child_id):
        row = one(conn,"SELECT * FROM children WHERE id=? AND parent_id=?",(child_id,p["parent_id"]))
        if not row: fail(404,"Child not found")
        return row

    def device_for(conn, p, device_id):
        row=one(conn,"SELECT d.* FROM devices d JOIN children c ON c.id=d.child_id WHERE d.id=? AND c.parent_id=?",(device_id,p["parent_id"]))
        if not row: fail(404,"Device not found")
        return row

    def agent(conn, access):
        d=one(conn,"SELECT * FROM devices WHERE access=? AND expires>? AND revoked=0",(digest(access),time.time()))
        if not d: fail(401,"Invalid device token")
        return d

    def bearer(req, conn):
        auth=req.headers.get("Authorization","")
        if not auth.startswith("Bearer "): fail(401,"Bearer token required")
        return agent(conn,auth[7:])

    def audit(conn, child_id, actor, req, action, before=None, after=None):
        run(conn,"INSERT INTO audit(child_id,ts,actor,ip,action,old,new) VALUES(?,?,?,?,?,?,?)",
            (child_id,time.time(),actor,req.client.host if req.client else "",action,dumps(before),dumps(after)))

    def report(conn, child_id, days):
        cutoff = datetime.now(timezone(timedelta(hours=7))).replace(hour=0,minute=0,second=0,microsecond=0).timestamp()-(days-1)*DAY
        args=(child_id,cutoff)
        where=" FROM events e JOIN devices d ON d.id=e.device_id WHERE d.child_id=? AND e.ts>=?"
        return {
            "days":days,
            "apps":rows(conn,"SELECT subject, SUM(duration_sec) AS seconds,COUNT(*) AS count"+where+" AND type='app_stop' GROUP BY subject ORDER BY seconds DESC LIMIT 10",args),
            "domains":rows(conn,"SELECT subject, COUNT(*) AS count"+where+" AND type='domain_query' GROUP BY subject ORDER BY count DESC LIMIT 10",args),
            "blocked":one(conn,"SELECT COUNT(*) AS count"+where+" AND type IN ('blocked_app','blocked_domain')",args)["count"],
            "requests":rows(conn,"SELECT r.id,r.device_id,r.ts,r.type,r.subject,r.state,r.response FROM requests r JOIN devices d ON d.id=r.device_id WHERE d.child_id=? AND r.ts>=? ORDER BY r.ts DESC",args)
        }

    def history(conn, child_id):
        return rows(conn,"SELECT ts,actor,action,old,new FROM audit WHERE child_id=? ORDER BY ts DESC LIMIT 100",(child_id,))

    def prune(conn):
        cutoff=time.time()-90*DAY
        for table,column in [("events","ts"),("requests","ts"),("audit","ts"),("commands","issued")]:
            run(conn,f"DELETE FROM {table} WHERE {column}<?",(cutoff,))
        run(conn,"DELETE FROM sessions WHERE expires<?",(time.time(),))
        run(conn,"DELETE FROM codes WHERE expires<?",(time.time(),))

    def command(conn,d,op,minutes=15):
        payload={"id":uid(),"type":op,"issued_at":time.time(),"minutes":minutes,"generation":d["generation"]}
        payload["hmac"]=sign(payload,vault.decrypt(d["key"],d["id"]))
        run(conn,"INSERT INTO commands(id,device_id,payload,issued) VALUES(?,?,?,?)",
            (payload["id"],d["id"],dumps(payload),time.time()))
        return payload

    def pending(conn,d):
        return [json.loads(r["payload"]) for r in rows(conn,"SELECT payload FROM commands WHERE device_id=? AND ack=0 ORDER BY issued",(d["id"],))]

    @app.get("/health")
    def health(): return {"status":"ok"}

    @app.post("/auth/login")
    def login(body:dict,req:Request):
        name=clean(body.get("username"),80).lower()
        pw=body.get("password")
        if not isinstance(pw,str) or len(pw)>256: fail(422,"Invalid password")
        ip=req.client.host if req.client else "unknown"
        keys=("account:"+name,"ip:"+ip)
        now=time.time()
        with db.transaction() as conn:
            attempts=[one(conn,"SELECT * FROM attempts WHERE key=?",(k,)) for k in keys]
            if any(a and a["failures"]>=5 and a["until"]>now for a in attempts): fail(429,"Try again in 15 minutes")
            p=one(conn,"SELECT * FROM parents WHERE username=?",(name,))
            good=p is not None and password_match(pw,p["password"])
            if not good:
                for k,a in zip(keys,attempts):
                    n=a["failures"]+1 if a and a["until"]>now else 1
                    run(conn,"INSERT OR REPLACE INTO attempts VALUES(?,?,?)",(k,n,now+900))
            else:
                run(conn,"DELETE FROM attempts WHERE key=?",(keys[0],))
                raw,csrf=token(),token()
                run(conn,"INSERT INTO sessions VALUES(?,?,?,?)",(digest(raw),p["id"],csrf,now+12*3600))
        if not good: fail(401,"Invalid credentials")
        response=JSONResponse({"csrf":csrf,"username":name})
        response.set_cookie("ogk_session",raw,httponly=True,secure=True,samesite="lax",max_age=43200)
        return response

    @app.get("/auth/me")
    def me(req:Request):
        with db.transaction() as conn:
            p=parent(req,conn)
            return {"username":p["username"],"csrf":p["csrf"],"role":p["role"]}

    @app.post("/auth/logout")
    def logout(req:Request):
        with db.transaction() as conn:
            p=parent(req,conn,True)
            run(conn,"DELETE FROM sessions WHERE token=?",(p["token"],))
        response=JSONResponse({"ok":True})
        response.delete_cookie("ogk_session",secure=True,httponly=True,samesite="lax")
        return response

    @app.get("/parent/children")
    def children(req:Request):
        with db.transaction() as conn:
            p=parent(req,conn)
            prune(conn)
            result=rows(conn,"SELECT id,name,policy FROM children WHERE parent_id=?",(p["parent_id"],))
            for c in result:
                c["policy"]=json.loads(c["policy"])
                c["devices"]=rows(conn,"SELECT id,seen,used,revoked FROM devices WHERE child_id=?",(c["id"],))
            return result

    @app.post("/parent/children")
    def create_child(body:dict,req:Request):
        with db.transaction() as conn:
            p=parent(req,conn,True)
            child_id=uid()
            name=clean(body.get("name"),80)
            policy=initial_policy(child_id,p["username"])
            run(conn,"INSERT INTO children VALUES(?,?,?,?)",(child_id,p["parent_id"],name,dumps(policy)))
            audit(conn,child_id,p["username"],req,"create_child",after={"name":name})
            return {"id":child_id}

    @app.post("/parent/children/{child_id}/pair")
    def pair(child_id:str,req:Request):
        with db.transaction() as conn:
            p=parent(req,conn,True)
            owned(conn,p,child_id)
            code="".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(8))
            run(conn,"INSERT INTO codes VALUES(?,?,?)",(digest(code),child_id,time.time()+600))
            audit(conn,child_id,p["username"],req,"create_pairing")
            return {"code":code,"expires_in":600}

    @app.post("/enroll")
    def enroll(body:dict,req:Request):
        code=clean(body.get("code"),8).upper()
        fingerprint=clean(body.get("fingerprint"),64)
        if not re.fullmatch("[0-9a-f]{64}",fingerprint): fail(422,"Invalid fingerprint")
        with db.transaction() as conn:
            row=one(conn,"SELECT * FROM codes WHERE code=? AND expires>?",(digest(code),time.time()))
            if not row: fail(401,"Invalid pairing code")
            if one(conn,"SELECT id FROM devices WHERE fingerprint=?",(fingerprint,)): fail(409,"Already paired")
            if run(conn,"DELETE FROM codes WHERE code=?",(digest(code),)).rowcount!=1: fail(409,"Code already used")
            device_id,refresh,key=uid(),token(),secrets.token_hex(32)
            run(conn,"INSERT INTO devices(id,child_id,fingerprint,key,refresh) VALUES(?,?,?,?,?)",
                (device_id,row["child_id"],fingerprint,vault.encrypt(key,device_id),digest(refresh)))
            audit(conn,row["child_id"],"device",req,"enroll",after={"device_id":device_id})
            return {"device_id":device_id,"child_id":row["child_id"],"refresh_token":refresh,"hmac_key":key}

    @app.post("/auth/refresh")
    def refresh(body:dict):
        with db.transaction() as conn:
            d=one(conn,"SELECT * FROM devices WHERE id=? AND refresh=? AND revoked=0",(body.get("device_id"),digest(clean(body.get("refresh_token"),128))))
            if not d: fail(401,"Invalid refresh token")
            access=token()
            run(conn,"UPDATE devices SET access=?,expires=? WHERE id=?",(digest(access),time.time()+900,d["id"]))
            return {"access_token":access,"expires_in":900}

    @app.post("/parent/children/{child_id}/policy")
    def edit_policy(child_id:str,body:dict,req:Request):
        with db.transaction() as conn:
            p=parent(req,conn,True)
            child=owned(conn,p,child_id)
            old=json.loads(child["policy"])
            new=dict(old)
            allowed={"weekday_minutes","weekend_minutes","slots","category_actions","blocked_domains","allowed_domains","blocked_apps","allowed_apps","safesearch","block_doh","reason"}
            if set(body)-allowed: fail(422,"Unknown field")
            new.update(body)
            new.update(version=old["version"]+1,author=p["username"],set_by=p["username"])
            try:
                validate(new)
                clean(new["reason"],250)
                if not isinstance(new["category_actions"],dict) or any(v not in ("allow","block") for v in new["category_actions"].values()): raise ValueError()
                for field in ("blocked_domains","allowed_domains","blocked_apps","allowed_apps"):
                    if not isinstance(new[field],list) or len(new[field])>200: raise ValueError()
                    for item in new[field]:
                        if isinstance(item,dict) and field.endswith("apps"):
                            subject(item.get("name","")); clean(item.get("label",""),100,True)
                            if item.get("sha256") and not re.fullmatch("[0-9a-fA-F]{64}",item["sha256"]): raise ValueError()
                        else: 
                            if not subject(item): raise ValueError()
                if any(type(new[k]) is not bool for k in ("safesearch","block_doh")): raise ValueError()
            except (ValueError,TypeError,KeyError): fail(422,"Invalid policy")
            new["category_actions"]["adult"]="block"
            run(conn,"UPDATE children SET policy=? WHERE id=?",(dumps(new),child_id))
            audit(conn,child_id,p["username"],req,"policy",old,new)
            return new

    @app.get("/policy")
    def policy(req:Request):
        with db.transaction() as conn:
            d=bearer(req,conn)
            p=json.loads(one(conn,"SELECT policy FROM children WHERE id=?",(d["child_id"],))["policy"])
            p.update(expires_at=time.time()+7*DAY,server_host=host)
            signature=sign(p,vault.decrypt(d["key"],d["id"]))
            return {"policy":p,"signature":signature,"hmac":signature}

    @app.post("/heartbeat")
    def heartbeat(body:dict,req:Request):
        with db.transaction() as conn:
            d=bearer(req,conn)
            if body.get("device_id")!=d["id"]: fail(403,"Device mismatch")
            used=body.get("used_seconds",0)
            if not isinstance(used,(int,float)) or not 0<=used<=2*DAY: fail(422,"Invalid usage")
            run(conn,"UPDATE devices SET seen=?,used=? WHERE id=?",(time.time(),used,d["id"]))
            prune(conn)
            child=one(conn,"SELECT policy FROM children WHERE id=?",(d["child_id"],))
            today=report(conn,d["child_id"],1)
            week=report(conn,d["child_id"],7)
            h=history(conn,d["child_id"])
            return {"server_time":time.time(),"policy_version":json.loads(child["policy"])["version"],
                "generation":d["generation"],"commands":pending(conn,d),
                "child_view":{"summary":f"Hôm nay: {today['blocked']} lần chặn; tuần: {week['blocked']} lần chặn.",
                "daily":today,"weekly":week,"audit":h,"policy":json.loads(child["policy"]),
                "responses":[r["response"] for r in week["requests"] if r["response"]],
                "history":[f"{a['actor']}: {a['action']}" for a in h[:10]]}}

    def upload(kind,body,req):
        items=body.get("items")
        if not isinstance(items,list) or len(items)>100: fail(422,"Expected items")
        with db.transaction() as conn:
            d=bearer(req,conn)
            if body.get("generation",0)!=d["generation"]: fail(409,"Stale generation")
            accepted=[]
            for item in items:
                try: item_id=str(uuid.UUID(item["id"])); data=item["data"]
                except (ValueError,TypeError,KeyError): fail(422,"Invalid item")
                if not isinstance(data,dict) or data.get("child_id")!=d["child_id"]: fail(403,"Child mismatch")
                if kind=="events":
                    if set(data)!=EVENT_FIELDS or data["device_id"]!=d["id"] or data["type"] not in EVENT_TYPES: fail(422,"Invalid event fields")
                    ts=timestamp(data["ts"])
                    if not time.time()-90*DAY<=ts<=time.time()+300: fail(422,"Timestamp outside retention")
                    duration=data["duration_sec"]
                    if not isinstance(duration,(float,int)) or not 0<=duration<=DAY: fail(422,"Invalid duration")
                    run(conn,"INSERT OR IGNORE INTO events VALUES(?,?,?,?,?,?,?)",
                        (item_id,d["id"],ts,data["type"],subject(data["subject"]),duration,clean(data["policy_id"],100)))
                else:
                    typ={"extra_time":"more_time","wrong_block":"report_wrong_block"}.get(data.get("type"),data.get("type"))
                    if typ not in ("more_time","report_wrong_block"): fail(422,"Invalid request type")
                    run(conn,"INSERT OR IGNORE INTO requests(id,device_id,ts,type,subject) VALUES(?,?,?,?,?)",
                        (item_id,d["id"],time.time(),typ,subject(data.get("subject",""))))
                accepted.append(item_id)
            return {"accepted_ids":accepted}

    @app.post("/events")
    def events(body:dict,req:Request): return upload("events",body,req)

    @app.post("/requests")
    def requests(body:dict,req:Request): return upload("requests",body,req)

    @app.get("/parent/children/{child_id}/report")
    def parent_report(child_id:str,req:Request,days:int=1):
        if days not in (1,7): fail(422,"Use 1 or 7 days")
        with db.transaction() as conn:
            owned(conn,parent(req,conn),child_id)
            prune(conn)
            return report(conn,child_id,days)

    @app.get("/parent/children/{child_id}/audit")
    def parent_audit(child_id:str,req:Request):
        with db.transaction() as conn:
            owned(conn,parent(req,conn),child_id)
            return history(conn,child_id)

    @app.post("/parent/devices/{device_id}/command")
    def send_command(device_id:str,body:dict,req:Request):
        op=body.get("type")
        if op not in ("lock","unlock","add_time","erase","revoke"): fail(422,"Invalid command")
        with db.transaction() as conn:
            p=parent(req,conn,True)
            d=device_for(conn,p,device_id)
            if d["revoked"]: fail(409,"Device revoked")
            if op=="erase":
                for table in ("events","requests","commands"):
                    run(conn,f"DELETE FROM {table} WHERE device_id=?",(device_id,))
                run(conn,"UPDATE devices SET generation=generation+1,used=0 WHERE id=?",(device_id,))
                d["generation"]+=1
            if op=="revoke":
                run(conn,"UPDATE devices SET revoked=1,access=NULL,refresh='' WHERE id=?",(device_id,))
                result={"revoked":True}
            else: result=command(conn,d,op)
            audit(conn,d["child_id"],p["username"],req,op,after={"device_id":device_id})
            return result

    @app.post("/parent/requests/{request_id}/respond")
    def respond(request_id:str,body:dict,req:Request):
        with db.transaction() as conn:
            p=parent(req,conn,True)
            r=one(conn,"SELECT * FROM requests WHERE id=?",(request_id,))
            if not r: fail(404,"Request not found")
            d=device_for(conn,p,r["device_id"])
            if r["state"]!="pending": fail(409,"Already resolved")
            approved=body.get("approved")
            if type(approved) is not bool: fail(422,"approved must be boolean")
            answer=clean(body.get("response"),250)
            if run(conn,"UPDATE requests SET state=?,response=? WHERE id=? AND state='pending'",("approved" if approved else "denied",answer,request_id)).rowcount!=1: fail(409,"Already resolved")
            if approved and r["type"]=="more_time": command(conn,d,"add_time")
            audit(conn,d["child_id"],p["username"],req,"respond",after={"request_id":request_id,"approved":approved,"response":answer})
            return {"ok":True}

    @app.post("/commands/ack")
    def acknowledge(body:dict,req:Request):
        with db.transaction() as conn:
            d=bearer(req,conn)
            run(conn,"UPDATE commands SET ack=1 WHERE id=? AND device_id=?",(body.get("ack"),d["id"]))
            return {"ok":True}

    @app.websocket("/commands")
    async def commands(ws:WebSocket):
        await ws.accept()
        try:
            auth=await asyncio.wait_for(ws.receive_json(),5)
            access=auth.get("access_token","")
            while True:
                with db.transaction() as conn:
                    d=agent(conn,access)
                    todo=pending(conn,d)
                for cmd in todo:
                    await ws.send_json(cmd)
                    ack=await asyncio.wait_for(ws.receive_json(),5)
                    if ack.get("ack")!=cmd["id"]: raise ValueError("Invalid acknowledgment")
                    with db.transaction() as conn:
                        agent(conn,access)
                        run(conn,"UPDATE commands SET ack=1 WHERE id=? AND device_id=?",(cmd["id"],d["id"]))
                await asyncio.sleep(.5)
        except (WebSocketDisconnect,asyncio.TimeoutError,ValueError,HTTPException):
            try: await ws.close(code=1008)
            except RuntimeError: pass

    @app.middleware("http")
    async def security_headers(request,call_next):
        if request.headers.get("Content-Length","0").isdigit() and int(request.headers.get("Content-Length","0"))>1024*1024:
            return JSONResponse({"detail":"Payload too large"},status_code=413)
        response=await call_next(request)
        response.headers["Cache-Control"]="no-store"
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["X-Frame-Options"]="DENY"
        response.headers["Strict-Transport-Security"]="max-age=31536000"
        response.headers["Content-Security-Policy"]="default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        return response

    @app.get("/")
    def dashboard(): return FileResponse(ROOT/"dashboard/parent/index.html")

    app.mount("/static",StaticFiles(directory=ROOT/"dashboard/parent"),name="static")
    return app

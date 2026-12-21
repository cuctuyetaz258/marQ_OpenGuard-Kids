"""API integration scenarios using an isolated synthetic database."""
import os
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from datetime import datetime, timezone
from fastapi.testclient import TestClient

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"agent"))
from server.main import create_app
from server.models import run
from server.security import password_hash,sign
from sync import verify,verify_command

class Product(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app=create_app(Path(self.tmp.name)/"lab.sqlite","ab"*32)
        self.addCleanup(self.app.state.db.engine.dispose)
        with self.app.state.db.transaction() as conn:
            for name in ("parent1","parent2"):
                run(conn,"INSERT INTO parents(id,username,password) VALUES(?,?,?)",(name,name,password_hash("synthetic123")))
        self.client=TestClient(self.app,base_url="https://testserver")
        self.addCleanup(self.client.close)
        self.csrf=self.login(self.client,"parent1")
        self.child=self.post("/parent/children",{"name":"Lab child"})["id"]
        self.device=self.enroll()
        self.auth={"Authorization":"Bearer "+self.client.post("/auth/refresh",json={"device_id":self.device["device_id"],"refresh_token":self.device["refresh_token"]}).json()["access_token"]}

    def login(self,client,name):
        r=client.post("/auth/login",json={"username":name,"password":"synthetic123"})
        self.assertEqual(r.status_code,200,r.text)
        return {"X-CSRF-Token":r.json()["csrf"]}

    def post(self,path,data):
        r=self.client.post(path,json=data,headers=self.csrf)
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def enroll(self):
        code=self.post(f"/parent/children/{self.child}/pair",{})["code"]
        r=self.client.post("/enroll",json={"code":code,"fingerprint":uuid.uuid4().hex*2})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(self.client.post("/enroll",json={"code":code,"fingerprint":"a"*64}).status_code,401)
        return r.json()

    def policy(self):
        r=self.client.get("/policy",headers=self.auth)
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def heartbeat(self):
        r=self.client.post("/heartbeat",headers=self.auth,json={"device_id":self.device["device_id"],"policy_version":0,"used_seconds":12})
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def event(self,kind="blocked_domain"):
        return {"id":str(uuid.uuid4()),"data":{"ts":datetime.now(timezone.utc).isoformat(),"device_id":self.device["device_id"],
            "child_id":self.child,"type":kind,"subject":"example.org","duration_sec":0,"policy_id":self.policy()["policy"]["id"]}}

    def upload(self,kind,items,generation=0):
        return self.client.post("/"+kind,headers=self.auth,json={"items":items,"generation":generation})

    def test_pair_policy_and_signature(self):
        old=verify(self.policy(),self.device["hmac_key"])
        new=self.post(f"/parent/children/{self.child}/policy",{"weekday_minutes":60,"reason":"Lab"})
        self.assertEqual(new["version"],old["version"]+1)
        self.assertEqual(self.heartbeat()["policy_version"],new["version"])
        envelope=self.policy()
        self.assertEqual(verify(envelope,self.device["hmac_key"])["weekday_minutes"],60)
        envelope["policy"]["weekday_minutes"]=99
        with self.assertRaises(ValueError): verify(envelope,self.device["hmac_key"])

    def test_report_privacy_idempotency_and_child_view(self):
        item=self.event()
        for _ in range(2): self.assertEqual(self.upload("events",[item]).json()["accepted_ids"],[item["id"]])
        item2=self.event("domain_query")
        item2["data"]["subject"]="https://example.org/secret"
        self.assertEqual(self.upload("events",[item2]).status_code,422)
        item3=self.event()
        item3["data"]["url"]="secret"
        self.assertEqual(self.upload("events",[item3]).status_code,422)
        report=self.client.get(f"/parent/children/{self.child}/report").json()
        view=self.heartbeat()["child_view"]
        self.assertEqual(report,view["daily"])
        self.assertEqual(report["blocked"],1)

    def test_request_approval_websocket_and_ack(self):
        item={"id":str(uuid.uuid4()),"data":{"type":"more_time","child_id":self.child,"subject":""}}
        self.assertEqual(self.upload("requests",[item]).status_code,200)
        self.post("/parent/requests/"+item["id"]+"/respond",{"approved":True,"response":"15 minutes"})
        with self.client.websocket_connect("/commands") as ws:
            ws.send_json({"access_token":self.auth["Authorization"][7:]})
            cmd=ws.receive_json()
            verify_command(cmd,self.device["hmac_key"])
            self.assertEqual(cmd["type"],"add_time")
            ws.send_json({"ack":cmd["id"]})
            time.sleep(.2)
        self.assertEqual(self.heartbeat()["commands"],[])

    def test_erase_generation_and_revocation(self):
        item=self.event()
        self.assertEqual(self.upload("events",[item]).status_code,200)
        url="/parent/devices/"+self.device["device_id"]+"/command"
        erase=self.post(url,{"type":"erase"})
        self.assertEqual(erase["generation"],1)
        self.assertEqual(self.upload("events",[item]).status_code,409)
        self.assertEqual(self.heartbeat()["child_view"]["daily"]["blocked"],0)
        self.post(url,{"type":"revoke"})
        self.assertEqual(self.client.get("/policy",headers=self.auth).status_code,401)

    def test_access_control_and_csrf(self):
        self.assertEqual(self.client.post(f"/parent/children/{self.child}/pair",json={}).status_code,403)
        with TestClient(self.app,base_url="https://testserver") as other:
            csrf=self.login(other,"parent2")
            self.assertEqual(other.get(f"/parent/children/{self.child}/report").status_code,404)
            self.assertEqual(other.post(f"/parent/devices/{self.device['device_id']}/command",headers=csrf,json={"type":"lock"}).status_code,404)
        self.post("/auth/logout",{})
        self.assertEqual(self.client.get("/parent/children").status_code,401)

    def test_login_lockout(self):
        with TestClient(self.app,base_url="https://testserver") as other:
            for _ in range(5):
                self.assertEqual(other.post("/auth/login",json={"username":"parent2","password":"incorrect123"}).status_code,401)
            self.assertEqual(other.post("/auth/login",json={"username":"parent2","password":"synthetic123"}).status_code,429)

if __name__=="__main__": unittest.main()

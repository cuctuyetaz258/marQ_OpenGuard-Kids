"""Single end-to-end test across real TLS, server, agent, and TV2 DNS decision."""
import socket
import sys
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path
import ssl

import httpx
import uvicorn
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"agent"))
from runtime import Agent
from sync import Remote
from server.main import create_app
from server.models import run
from server.security import password_hash
from server.lab_tls import generate
from filters.domain_filter import DomainFilter
from filters.notices import make_event,BlockNotice

class E2E(unittest.TestCase):
    def test_real_server_agent_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            pem,key=generate(folder,"localhost")
            app=create_app(folder/"lab.sqlite","aa"*32)
            with app.state.db.transaction() as conn:
                run(conn,"INSERT INTO parents(id,username,password) VALUES(?,?,?)",("parent","parent",password_hash("labpassword123")))
            sock=socket.socket()
            sock.bind(("127.0.0.1",0))
            sock.listen(32)
            port=sock.getsockname()[1]
            server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=port,ssl_certfile=str(pem),ssl_keyfile=str(key),log_level="warning"))
            worker=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True)
            worker.start()
            for _ in range(100):
                if server.started: break
                time.sleep(.05)
            self.assertTrue(server.started)
            base=f"https://localhost:{port}"
            ctx=ssl.create_default_context(cafile=str(pem))
            agent=None
            try:
                with httpx.Client(base_url=base,verify=ctx,trust_env=False,timeout=5) as parent:
                    csrf=parent.post("/auth/login",json={"username":"parent","password":"labpassword123"}).json()["csrf"]
                    parent.headers["X-CSRF-Token"]=csrf
                    child=parent.post("/parent/children",json={"name":"Synthetic"}).json()["id"]
                    code=parent.post(f"/parent/children/{child}/pair",json={}).json()["code"]
                    remote=Remote(base,pem)
                    identity=remote.call("/enroll",{"code":code,"fingerprint":"a"*64})
                    agent=Agent(folder,dict(server=base,**identity))
                    packet={"idle":0,"locked":False}
                    agent.desktop(packet)
                    agent.heartbeat()
                    result=parent.post(f"/parent/children/{child}/policy",json={"blocked_domains":["test.example"],"reason":"Lab DNS"}).json()
                    agent.heartbeat()
                    filter_policy=agent.filter_policy()
                    self.assertEqual(filter_policy.version,result["version"])
                    decision=DomainFilter(filter_policy).decide("test.example")
                    self.assertTrue(decision.blocked)
                    agent.desktop(packet)
                    agent.filter_event(make_event("blocked_domain",decision.subject,filter_policy.policy_id,identity["device_id"],child))
                    agent.filter_notice(BlockNotice("domain",decision.subject,"Lab",decision.reason,decision.rule_owner,filter_policy.policy_id))
                    self.assertTrue(agent.desktop(packet)["reason"])
                    agent.desktop(dict(packet,request="wrong_block",request_id=uuid.uuid4().hex))
                    agent.heartbeat()
                    report=parent.get(f"/parent/children/{child}/report").json()
                    self.assertEqual(report["blocked"],1)
                    self.assertEqual(report["requests"][0]["subject"],decision.subject)
                    agent.desktop(packet)
                    worker_ws=threading.Thread(target=agent.command_loop,daemon=True)
                    worker_ws.start()
                    # Đo từ lúc gửi lệnh; thời gian mở kết nối lần đầu không tính vào giới hạn 5 giây
                    self.assertTrue(agent.command_online.wait(20))
                    start=time.monotonic()
                    cmd=parent.post(f"/parent/devices/{identity['device_id']}/command",json={"type":"add_time"})
                    self.assertEqual(cmd.status_code,200)
                    while time.monotonic()-start<5 and agent.cache.get("usage",{}).get("bonus",0)==0: time.sleep(.05)
                    self.assertEqual(agent.cache.get("usage")["bonus"],900)
                    print(f"TLS/WSS add_time observed in {time.monotonic()-start:.3f}s")
                    agent.stop.set()
                    worker_ws.join(timeout=6)
                    self.assertFalse(worker_ws.is_alive())
            finally:
                if agent:
                    agent.stop.set()
                    agent.cache.db.close()
                server.should_exit=True
                worker.join(timeout=7)
                app.state.db.engine.dispose()
                sock.close()

if __name__=="__main__": unittest.main()

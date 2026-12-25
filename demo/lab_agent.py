"""Safe synthetic device: real enrollment/sync; no OS lock, DNS changes or process scans."""
import argparse
import getpass
import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"agent"))
from runtime import Agent
from sync import Remote
from filters.domain_filter import DomainFilter
from filters.notices import make_event,BlockNotice

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--server",default="https://localhost:8443")
    parser.add_argument("--cert",default=".lab-tls/server.pem")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        shutil.copyfile(args.cert,folder/"server.pem")
        remote=Remote(args.server,folder/"server.pem")
        identity=remote.call("/enroll",{"code":getpass.getpass("Pair code: "),"fingerprint":uuid.uuid4().hex*2})
        agent=Agent(folder,dict(server=args.server,**identity))
        packet={"idle":0,"locked":False}
        def visible():
            while not agent.stop.is_set():
                agent.desktop(packet)
                agent.stop.wait(1)
        threads=[threading.Thread(target=f,daemon=True) for f in (visible,agent.network_loop,agent.command_loop)]
        for t in threads: t.start()
        print("SYNTHETIC LAB ONLY. Commands: status | domain example.org | more | wrong | quit")
        try:
            while True:
                line=input("lab> ").strip().split(maxsplit=1)
                if not line: continue
                if line[0]=="quit": break
                if line[0]=="status":
                    print(json.dumps(agent.desktop(packet),ensure_ascii=False,indent=2))
                elif line[0]=="domain" and len(line)==2:
                    p=agent.filter_policy()
                    d=DomainFilter(p).decide(line[1])
                    agent.filter_event(make_event("blocked_domain" if d.blocked else "domain_query",d.subject,p.policy_id,identity["device_id"],identity["child_id"]))
                    if d.blocked:
                        agent.filter_notice(BlockNotice("domain",d.subject,d.category_label,d.reason,d.rule_owner,p.policy_id))
                    print("BLOCK" if d.blocked else "ALLOW",d.reason)
                elif line[0] in ("more","wrong"):
                    agent.desktop(dict(packet,request="extra_time" if line[0]=="more" else "wrong_block",request_id=uuid.uuid4().hex))
                    print("Queued. Wait for heartbeat.")
                else: print("Unknown command")
        finally:
            agent.stop.set()
            for t in threads: t.join(timeout=6)
            agent.cache.db.close()

if __name__=="__main__": main()

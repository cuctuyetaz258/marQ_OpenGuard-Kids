import hashlib
import hmac
import json
from datetime import datetime
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "agent"))
from runtime import Agent
from screen_time import tick, validate
from sync import verify

KEY = "ab"*32


def envelope():
    policy = dict(id="p1", version=1, weekday_minutes=3, weekend_minutes=10,
                  slots=["1"*48]*7, reason="Giờ sử dụng", author="Ba", expires_at=time.time()+86400)
    raw=json.dumps(policy, sort_keys=True, separators=(",",":"), ensure_ascii=False).encode()
    return dict(policy=policy, signature=hmac.new(bytes.fromhex(KEY),raw,hashlib.sha256).hexdigest())


class Rules(unittest.TestCase):
    def setUp(self):
        self.p=envelope()["policy"]
        self.day=datetime(2026,12,7,12)
        self.s={}

    def step(self, elapsed, idle=0, locked=False):
        return tick(self.p,self.s,self.day,elapsed,idle,locked)

    def test_warning_once(self):
        self.assertEqual(self.step(120)["warnings"],[60])
        self.assertEqual(self.step(1)["warnings"],[])

    def test_grace_boundary(self):
        self.assertEqual(self.step(180)["grace"],60)
        self.assertFalse(self.step(59)["lock"])
        self.assertTrue(self.step(1)["lock"])

    def test_idle_and_locked(self):
        self.step(4,302)
        self.step(4,400)
        self.step(4,0,True)
        self.assertEqual(self.s["used"],2)

    def test_schedule(self):
        self.p["slots"][0]="0"*48
        self.assertTrue(self.step(0)["lock"])

    def test_weekend(self):
        self.day=datetime(2026,12,12,12)
        self.assertEqual(self.step(0)["remaining"],600)

    def test_rollback(self):
        self.step(40)
        self.day=datetime(2026,12,6,23)
        self.assertEqual(self.step(0)["remaining"],140)

    def test_tampering(self):
        e=envelope()
        e["policy"]["weekday_minutes"]=100
        with self.assertRaises(ValueError):
            verify(e,KEY)

    def test_bad_schedule(self):
        self.p["slots"]=["1"]*7
        with self.assertRaises(ValueError):
            validate(self.p)


class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fake=patch("runtime.Remote").start()
        self.addCleanup(patch.stopall)
        self.agent=self.open()
        self.packet=dict(idle=0,locked=False)
        self.e=envelope()
        with self.agent.cache.transaction():
            self.agent.cache.put("policy",self.e)
        self.agent.desktop(self.packet)

    def open(self):
        a=Agent(Path(self.tmp.name),dict(server="https://test",device_id="d",child_id="c",
                                         refresh_token="refresh",hmac_key=KEY))
        self.addCleanup(a.cache.db.close)
        return a

    def test_command_retry_after_restart(self):
        cmd=dict(id="once",type="add_15")
        self.agent.apply_command(cmd)
        second=self.open()
        second.apply_command(cmd)
        self.assertEqual(second.cache.get("usage")["bonus"],900)

    def test_block_reason_and_schema(self):
        self.agent.report_block("blocked_domain","example.org","Mẹ","Giờ học")
        self.assertEqual(self.agent.desktop(self.packet)["reason"],"Giờ học")
        _,_,event=self.agent.cache.batch()[0]
        self.assertEqual(set(event),set("ts device_id child_id type subject duration_sec policy_id".split()))

    def test_retry_and_ack(self):
        packet=dict(self.packet,request="wrong_block",request_id="a"*32)
        self.agent.desktop(packet)
        self.agent.desktop(packet)
        items=self.agent.cache.batch()
        self.assertEqual(len(items),1)
        key=items[0][0]
        api=self.agent.remote.call
        auth={"access_token":"token"}
        hb={"policy_version":1}
        api.side_effect=[auth,hb,OSError("offline")]
        with self.assertRaises(OSError):
            self.agent.heartbeat()
        self.assertEqual(self.agent.cache.batch(),items)
        api.side_effect=[hb,{"accepted_ids":[key]}]
        self.agent.heartbeat()
        self.assertEqual(self.agent.cache.batch(),[])

    def test_erase(self):
        self.agent.report_block("blocked_domain","example.org","Mẹ","Giờ học")
        self.agent.apply_command(dict(id="erase-1",type="erase"))
        self.assertEqual(self.agent.cache.batch(),[])
        self.assertIsNone(self.agent.cache.get("child_view"))

    def test_foreground_app_schema_and_duration(self):
        p=self.e["policy"]
        with self.agent.cache.transaction():
            self.agent.app_usage(dict(self.packet,app="study.exe"),p,0)
            self.agent.app_usage(dict(self.packet,app="study.exe"),p,4)
            self.agent.app_usage(dict(self.packet,app="other.exe"),p,2)
        events=[body for _,kind,body in self.agent.cache.batch() if kind=="events"]
        self.assertEqual([(e["type"],e["subject"],e["duration_sec"]) for e in events],
                         [("app_start","study.exe",0),("app_stop","study.exe",6),("app_start","other.exe",0)])
        self.assertTrue(all(set(e)==set("ts device_id child_id type subject duration_sec policy_id".split()) for e in events))

    def test_expired_policy(self):
        with patch.object(self.agent,"now",return_value=self.e["policy"]["expires_at"]+1):
            self.assertFalse(self.agent.desktop(self.packet)["lock"])

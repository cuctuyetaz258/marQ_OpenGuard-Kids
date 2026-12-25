"""End-to-end agent transport against a disposable localhost contract fixture."""
import datetime as dt
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import ssl
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"unit"))
from test_member1 import KEY, envelope
from runtime import Agent
from sync import Remote


def certificate(folder):
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"localhost")])
    now=dt.datetime.now(dt.timezone.utc)
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now-dt.timedelta(hours=1))
          .not_valid_after(now+dt.timedelta(days=1))
          .add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True)
          .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]),critical=False)
          .sign(key,hashes.SHA256()))
    pem=folder/"server.pem"
    pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    private=folder/"tls.key"
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
    return pem, private


class Transport(unittest.TestCase):
    def test_enroll_sync_request_and_pin(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            pem,private=certificate(folder)
            accepted=[]
            policy=envelope()
            class Handler(BaseHTTPRequestHandler):
                def handle(self):
                    try:
                        super().handle()
                    except ConnectionResetError:
                        pass  # Client closes before HTTP on a pin mismatch.
                def log_message(self,*args):
                    pass
                def handle_json(self):
                    size=int(self.headers.get("Content-Length",0))
                    body=json.loads(self.rfile.read(size)) if size else {}
                    if self.path=="/enroll":
                        reply=dict(device_id="d",child_id="c",refresh_token="refresh",hmac_key=KEY)
                    elif self.path=="/auth/refresh":
                        reply=dict(access_token="access")
                    elif self.headers.get("Authorization")!="Bearer access":
                        self.send_error(401)
                        return
                    elif self.path=="/heartbeat":
                        reply=dict(policy_version=1,child_view=dict(summary="Hôm nay",responses=[],history=[]))
                    elif self.path=="/policy":
                        reply=policy
                    elif self.path=="/requests":
                        accepted.extend(row["id"] for row in body["items"])
                        reply=dict(accepted_ids=accepted)
                    else:
                        self.send_error(404)
                        return
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(json.dumps(reply).encode())
                do_GET=do_POST=handle_json
            server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
            ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(pem,private)
            server.socket=ctx.wrap_socket(server.socket,server_side=True)
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                url=f"https://localhost:{server.server_port}"
                client=Remote(url,pem)
                identity=client.call("/enroll",dict(code="TEST0001",fingerprint="test"))
                agent=Agent(folder,dict(server=url,**identity))
                try:
                    agent.heartbeat()
                    status=agent.desktop(dict(idle=0,locked=False,request="extra_time",request_id="b"*32))
                    self.assertEqual(status["report"]["summary"],"Hôm nay")
                    agent.heartbeat()
                    self.assertEqual(len(accepted),1)
                    self.assertEqual(agent.cache.batch(),[])
                    with patch.object(client,"pin",bytes(32)),self.assertRaises(ValueError):
                        client.call("/enroll",{})
                finally:
                    agent.cache.db.close()
            finally:
                server.shutdown()
                server.server_close()

    def test_pinned_websocket_command(self):
        from websockets.sync.server import serve
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            pem,key=certificate(folder)
            ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(pem,key)
            results=[]
            done=threading.Event()
            def handler(ws):
                results.append(json.loads(ws.recv(timeout=5)))
                from server.security import sign
                cmd=dict(id="cmd-1",type="add_15")
                cmd["hmac"]=sign(cmd,KEY)
                ws.send(json.dumps(cmd))
                results.append(json.loads(ws.recv(timeout=5)))
                done.set()
            with serve(handler,"127.0.0.1",0,ssl=ctx) as ws:
                threading.Thread(target=ws.serve_forever,daemon=True).start()
                port=ws.socket.getsockname()[1]
                a=Agent(folder,dict(server=f"https://localhost:{port}",hmac_key=KEY))
                a.seen=1
                with a.cache.transaction():
                    a.cache.put("access",dict(value="fixture"))
                worker=threading.Thread(target=a.command_loop,daemon=True)
                worker.start()
                try:
                    self.assertTrue(done.wait(10))
                    self.assertEqual(results,[{"access_token":"fixture"},{"ack":"cmd-1"}])
                    self.assertEqual(a.cache.get("usage")["bonus"],900)
                finally:
                    a.stop.set()
                    worker.join(timeout=5)
                    ws.shutdown()
                    a.cache.db.close()

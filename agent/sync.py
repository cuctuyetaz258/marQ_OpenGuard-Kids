"""Proposed TV3 contract: certificate-pinned HTTPS and signed policy envelopes."""
import hashlib
import hmac
import http.client
import json
import ssl
from pathlib import Path
from urllib.parse import urlsplit

from screen_time import validate


def verify(envelope, secret):
    policy = envelope["policy"]
    raw = json.dumps(policy, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    expected = hmac.digest(bytes.fromhex(secret), raw, "sha256").hex()
    if not hmac.compare_digest(expected, envelope["signature"]):
        raise ValueError("Invalid policy signature")
    validate(policy)
    return policy


def verify_command(command, secret):
    signature = command.get("hmac","")
    raw = json.dumps({k:v for k,v in command.items() if k!="hmac"},sort_keys=True,
                     separators=(",",":"),ensure_ascii=False).encode()
    expected = hmac.digest(bytes.fromhex(secret),raw,"sha256").hex()
    if not hmac.compare_digest(signature,expected):
        raise ValueError("Invalid command signature")
    if command.get("type") not in ("lock","unlock","add_time","add_15","erase"):
        raise ValueError("Invalid command type")
    return command


class RemoteError(ValueError):
    """Server trả mã lỗi HTTP; ``status`` cho biết có nên gửi lại hay không."""

    def __init__(self, path, status):
        super().__init__(f"{path} returned {status}")
        self.status = status


class Remote:
    def __init__(self, base, certificate):
        self.url = urlsplit(base)
        if self.url.scheme != "https" or not self.url.hostname or self.url.path not in ("", "/"):
            raise ValueError("Expected HTTPS server origin")
        self.context = ssl.create_default_context(cafile=str(certificate))
        self.context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
        der = ssl.PEM_cert_to_DER_cert(Path(certificate).read_text().strip())
        self.pin = hashlib.sha256(der).digest()

    def check_peer(self, sock):
        if hashlib.sha256(sock.getpeercert(binary_form=True)).digest() != self.pin:
            raise ValueError("Server certificate does not match the enrolled certificate")

    def call(self, path, payload=None, token=None, key=None):
        conn = http.client.HTTPSConnection(self.url.hostname, self.url.port or 443, context=self.context, timeout=4)
        try:
            conn.connect()
            self.check_peer(conn.sock)
            headers = {"Content-Type": "application/json"}
            if token:
                headers["Authorization"] = "Bearer " + token
            if key:
                headers["Idempotency-Key"] = key
            conn.request("GET" if payload is None else "POST", path,
                         None if payload is None else json.dumps(payload), headers)
            response = conn.getresponse()
            raw = response.read(1048577)
            if response.status >= 300:
                raise RemoteError(path, response.status)
            if len(raw) > 1048576:
                raise ValueError(f"{path} exceeded size limit")
            return json.loads(raw) if raw else {}
        finally:
            conn.close()

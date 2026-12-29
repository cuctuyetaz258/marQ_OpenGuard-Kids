"""IPC loopback. Đặt thời hạn I/O trước khi bắt tay hai chiều của multiprocessing."""
from contextlib import contextmanager
from multiprocessing.connection import Client, answer_challenge, deliver_challenge
import socket
import struct
import sys


def _set_timeout(peer, seconds):
    # Connection đọc trực tiếp từ socket. settimeout() của Python không áp dụng
    # cho các lệnh recv/send đó, nên đặt timeout của hệ điều hành.
    timeout = int(seconds * 1000) if sys.platform == "win32" else struct.pack(
        "@ll", int(seconds), int((seconds % 1) * 1_000_000)
    )
    sock = socket.socket(fileno=peer.fileno())
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVTIMEO, timeout)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, timeout)
    finally:
        sock.detach()  # Connection sở hữu handle


@contextmanager
def connect(address, authkey, timeout=2):
    with Client(address, family="AF_INET") as peer:
        _set_timeout(peer, timeout)
        answer_challenge(peer, authkey)
        deliver_challenge(peer, authkey)
        yield peer


@contextmanager
def accept(listener, authkey, timeout=2):
    with listener.accept() as peer:
        _set_timeout(peer, timeout)
        deliver_challenge(peer, authkey)
        answer_challenge(peer, authkey)
        yield peer

"""Đọc và tạo gói tin DNS ở dạng nhị phân (RFC 1035) — chỉ dùng thư viện chuẩn.

Một gói tin DNS gồm 5 phần nối tiếp nhau::

    +------------+  12 byte: ID, cờ (QR, RD, RA, RCODE...), số lượng mỗi phần
    |   Header   |
    +------------+  Câu hỏi: tên miền + loại bản ghi (A=IPv4, AAAA=IPv6...)
    |  Question  |
    +------------+  Câu trả lời: các bản ghi tài nguyên (RR)
    |   Answer   |
    +------------+
    | Authority  |
    +------------+
    | Additional |
    +------------+

Tên miền được mã hóa thành các nhãn có độ dài đứng trước:
"www.example.com" -> 3 'www' 7 'example' 3 'com' 0. Để tiết kiệm chỗ, câu trả lời
có thể dùng "con trỏ nén" (2 byte bắt đầu bằng 11) trỏ về tên đã xuất hiện trước.
"""

from __future__ import annotations

import ipaddress
import random
import struct
from dataclasses import dataclass
from typing import Optional

# Loại bản ghi thường gặp
QTYPE_A, QTYPE_NS, QTYPE_CNAME, QTYPE_SOA, QTYPE_PTR = 1, 2, 5, 6, 12
QTYPE_MX, QTYPE_TXT, QTYPE_AAAA, QTYPE_OPT, QTYPE_SVCB, QTYPE_HTTPS = 15, 16, 28, 41, 64, 65
QTYPE_NAMES = {1: "A", 2: "NS", 5: "CNAME", 6: "SOA", 12: "PTR", 15: "MX", 16: "TXT",
               28: "AAAA", 33: "SRV", 41: "OPT", 64: "SVCB", 65: "HTTPS"}

# Mã trả lời (RCODE)
RCODE_NOERROR, RCODE_FORMERR, RCODE_SERVFAIL, RCODE_NXDOMAIN, RCODE_REFUSED = 0, 1, 2, 3, 5

CLASS_IN = 1


class DNSError(ValueError):
    """Gói tin hỏng hoặc không đọc được."""


@dataclass
class Question:
    name: str
    qtype: int
    qclass: int
    end: int          # vị trí byte ngay sau phần câu hỏi

    @property
    def qtype_name(self) -> str:
        return QTYPE_NAMES.get(self.qtype, str(self.qtype))


@dataclass
class ResourceRecord:
    name: str
    rtype: int
    rclass: int
    ttl: int
    rdata: bytes                  # dữ liệu thô
    value: Optional[str] = None   # dạng dễ đọc với A/AAAA/CNAME


# ---------------------------------------------------------------- tên miền
def encode_name(name: str) -> bytes:
    """'www.example.com' -> b'\\x03www\\x07example\\x03com\\x00'."""
    out = bytearray()
    for label in name.strip(".").split("."):
        if not label:
            continue
        raw = label.encode("idna") if not label.isascii() else label.encode("ascii")
        if len(raw) > 63:
            raise DNSError("Nhãn dài quá 63 byte")
        out.append(len(raw))
        out += raw
    out.append(0)
    return bytes(out)


def read_name(data: bytes, offset: int) -> tuple[str, int]:
    """Đọc tên miền tại ``offset``, hỗ trợ con trỏ nén. Trả về (tên, vị trí kế tiếp)."""
    labels: list[str] = []
    jumped = False
    end = offset
    hops = 0
    while True:
        if offset >= len(data):
            raise DNSError("Tên miền vượt quá độ dài gói tin")
        length = data[offset]
        if length & 0xC0 == 0xC0:                      # con trỏ nén
            if offset + 1 >= len(data):
                raise DNSError("Con trỏ nén bị cắt cụt")
            pointer = ((length & 0x3F) << 8) | data[offset + 1]
            if not jumped:
                end = offset + 2
            jumped = True
            offset = pointer
            hops += 1
            if hops > 20:                              # chống vòng lặp vô hạn
                raise DNSError("Con trỏ nén lặp vòng")
            continue
        if length == 0:
            if not jumped:
                end = offset + 1
            break
        offset += 1
        labels.append(data[offset:offset + length].decode("ascii", errors="replace"))
        offset += length
    return ".".join(labels), end


# ---------------------------------------------------------------- đọc gói tin
def parse_header(data: bytes) -> tuple[int, int, int, int, int, int]:
    if len(data) < 12:
        raise DNSError("Gói tin ngắn hơn 12 byte")
    return struct.unpack("!HHHHHH", data[:12])


def parse_question(data: bytes) -> Question:
    _id, _flags, qdcount, *_ = parse_header(data)
    if qdcount < 1:
        raise DNSError("Không có câu hỏi")
    name, pos = read_name(data, 12)
    if pos + 4 > len(data):
        raise DNSError("Câu hỏi bị cắt cụt")
    qtype, qclass = struct.unpack("!HH", data[pos:pos + 4])
    return Question(name.lower(), qtype, qclass, pos + 4)


def get_rcode(data: bytes) -> int:
    return parse_header(data)[1] & 0x000F


def parse_answers(data: bytes) -> list[ResourceRecord]:
    """Đọc phần Answer của một gói trả lời."""
    _id, _flags, qd, an, _ns, _ar = parse_header(data)
    pos = 12
    for _ in range(qd):
        _, pos = read_name(data, pos)
        pos += 4
    records = []
    for _ in range(an):
        name, pos = read_name(data, pos)
        if pos + 10 > len(data):
            raise DNSError("Bản ghi bị cắt cụt")
        rtype, rclass, ttl, rdlen = struct.unpack("!HHIH", data[pos:pos + 10])
        pos += 10
        rdata = data[pos:pos + rdlen]
        value = None
        if rtype == QTYPE_A and rdlen == 4:
            value = str(ipaddress.IPv4Address(rdata))
        elif rtype == QTYPE_AAAA and rdlen == 16:
            value = str(ipaddress.IPv6Address(rdata))
        elif rtype == QTYPE_CNAME:
            value, _ = read_name(data, pos)
        records.append(ResourceRecord(name.lower(), rtype, rclass, ttl, rdata, value))
        pos += rdlen
    return records


# ---------------------------------------------------------------- tạo gói tin
def build_query(name: str, qtype: int = QTYPE_A, query_id: Optional[int] = None) -> bytes:
    """Tạo câu hỏi DNS (dùng cho công cụ đo và kiểm thử)."""
    qid = random.randint(0, 0xFFFF) if query_id is None else query_id
    header = struct.pack("!HHHHHH", qid, 0x0100, 1, 0, 0, 0)   # RD = 1: yêu cầu đệ quy
    return header + encode_name(name) + struct.pack("!HH", qtype, CLASS_IN)


def rr(name: str, rtype: int, ttl: int, rdata: bytes) -> bytes:
    """Mã hóa một bản ghi tài nguyên (không nén tên)."""
    return encode_name(name) + struct.pack("!HHIH", rtype, CLASS_IN, ttl, len(rdata)) + rdata


def a_record(name: str, ip: str, ttl: int) -> bytes:
    return rr(name, QTYPE_A, ttl, ipaddress.IPv4Address(ip).packed)


def aaaa_record(name: str, ip: str, ttl: int) -> bytes:
    return rr(name, QTYPE_AAAA, ttl, ipaddress.IPv6Address(ip).packed)


def cname_record(name: str, target: str, ttl: int) -> bytes:
    return rr(name, QTYPE_CNAME, ttl, encode_name(target))


def build_response(query: bytes, rcode: int = RCODE_NOERROR,
                   answers: Optional[list[bytes]] = None) -> bytes:
    """Tạo gói trả lời cho ``query`` với danh sách bản ghi đã mã hóa sẵn.

    Giữ nguyên ID và phần câu hỏi để máy khách ghép đúng câu hỏi - câu trả lời.
    """
    answers = answers or []
    qid, qflags, *_ = parse_header(query)
    try:
        q_end = parse_question(query).end
        question = query[12:q_end]
        qd = 1
    except DNSError:
        question, qd = b"", 0
    opcode_rd = qflags & 0x7900                       # giữ OPCODE và cờ RD
    flags = 0x8000 | opcode_rd | 0x0080 | (rcode & 0x000F)   # QR=1, RA=1
    header = struct.pack("!HHHHHH", qid, flags, qd, len(answers), 0, 0)
    return header + question + b"".join(answers)

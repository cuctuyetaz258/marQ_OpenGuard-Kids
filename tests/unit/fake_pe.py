"""Tạo tệp PE tối giản có bảng VERSIONINFO — chỉ dùng cho kiểm thử (không chạy được)."""
import struct


def _vs_block(key: str, value: bytes = b"", vtype: int = 1, children: bytes = b"", value_len=None) -> bytes:
    k = key.encode("utf-16-le") + b"\0\0"
    head = 6 + len(k)
    pad1 = (-head) % 4
    body = k + b"\0" * pad1 + value
    pad2 = (-(6 + len(body))) % 4 if children else 0
    body += b"\0" * pad2 + children
    if value_len is None:
        value_len = len(value) // 2 if vtype == 1 else len(value)
    blk = struct.pack("<HHH", 6 + len(body), value_len, vtype) + body
    return blk + b"\0" * ((-len(blk)) % 4)


def version_blob(strings: dict) -> bytes:
    entries = b"".join(_vs_block(k, v.encode("utf-16-le") + b"\0\0") for k, v in strings.items())
    table = _vs_block("040904b0", children=entries)
    sfi = _vs_block("StringFileInfo", children=table)
    fixed = struct.pack("<13I", 0xFEEF04BD, 0x10000, *([0] * 11))
    return _vs_block("VS_VERSION_INFO", fixed, vtype=0, children=sfi)


def make_pe(path, strings: dict) -> None:
    blob = version_blob(strings)
    sect_rva, file_align = 0x1000, 0x200
    # Thư mục tài nguyên: gốc -> RT_VERSION(16) -> id 1 -> ngôn ngữ 1033 -> data entry
    def rdir(entries):
        return struct.pack("<IIHHHH", 0, 0, 0, 0, 0, len(entries)) + b"".join(
            struct.pack("<II", i, o) for i, o in entries)
    d0, d1, d2 = 0, 24, 48
    de = 72
    data_off = 88
    rsrc = (rdir([(16, 0x80000000 | d1)]) + rdir([(1, 0x80000000 | d2)]) + rdir([(1033, de)])
            + struct.pack("<IIII", sect_rva + data_off, len(blob), 0, 0))
    rsrc = rsrc.ljust(data_off, b"\0") + blob
    raw = rsrc + b"\0" * ((-len(rsrc)) % file_align)

    opt = bytearray(240)                       # PE32+ optional header
    struct.pack_into("<H", opt, 0, 0x20B)
    struct.pack_into("<I", opt, 32, 0x1000)    # SectionAlignment
    struct.pack_into("<I", opt, 36, file_align)
    struct.pack_into("<I", opt, 56, sect_rva + len(raw))   # SizeOfImage
    struct.pack_into("<I", opt, 60, 0x200)     # SizeOfHeaders
    struct.pack_into("<I", opt, 108, 16)       # NumberOfRvaAndSizes
    struct.pack_into("<II", opt, 112 + 2 * 8, sect_rva, len(rsrc))   # Resource dir

    dos = bytearray(64); dos[:2] = b"MZ"; struct.pack_into("<I", dos, 0x3C, 64)
    coff = b"PE\0\0" + struct.pack("<HHIIIHH", 0x8664, 1, 0, 0, 0, len(opt), 0x22)
    sec = b".rsrc\0\0\0" + struct.pack("<IIIIIIHHI", len(rsrc), sect_rva, len(raw), 0x200, 0, 0, 0, 0, 0x40000040)
    hdr = bytes(dos) + coff + bytes(opt) + sec
    with open(path, "wb") as f:
        f.write(hdr.ljust(0x200, b"\0") + raw)

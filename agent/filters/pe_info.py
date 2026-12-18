"""Đọc thông tin phiên bản (VERSIONINFO) nằm bên trong tệp .exe của Windows.

Mỗi tệp .exe thường mang một bảng thông tin do nhà phát hành ghi lúc biên dịch:
``OriginalFilename``, ``ProductName``, ``CompanyName``... Đổi tên tệp trong Explorer
KHÔNG làm thay đổi bảng này. Bộ kiểm soát ứng dụng dùng ``OriginalFilename`` để nhận ra
một ứng dụng bị chặn đã bị đổi tên, kể cả khi đó là phiên bản mới (mã SHA-256 khác).

Chỉ dùng thư viện chuẩn. Đọc theo cấu trúc PE/COFF và VS_VERSIONINFO của Microsoft;
tệp hỏng hoặc không có bảng thông tin thì trả về rỗng, không bao giờ ném lỗi.
"""

from __future__ import annotations

import os
import struct
import threading
from typing import Optional

RT_VERSION = 16
_MAX_RESOURCE = 1 << 20      # bảng phiên bản thật chỉ vài KB; chặn tệp hỏng đòi đọc quá nhiều


def _u16(b: bytes, o: int) -> int:
    return struct.unpack_from("<H", b, o)[0]


def _u32(b: bytes, o: int) -> int:
    return struct.unpack_from("<I", b, o)[0]


def _read_at(f, offset: int, size: int) -> bytes:
    f.seek(offset)
    data = f.read(size)
    if len(data) != size:
        raise ValueError("tệp bị cắt cụt")
    return data


def _version_blob(path: str) -> Optional[bytes]:
    """Tìm và trả về khối dữ liệu RT_VERSION trong tệp PE (hoặc None)."""
    with open(path, "rb") as f:
        dos = _read_at(f, 0, 64)
        if dos[:2] != b"MZ":
            return None
        pe_off = _u32(dos, 0x3C)
        coff = _read_at(f, pe_off, 24)
        if coff[:4] != b"PE\0\0":
            return None
        n_sections = _u16(coff, 6)
        opt_size = _u16(coff, 20)
        opt = _read_at(f, pe_off + 24, opt_size)
        magic = _u16(opt, 0)
        if magic == 0x10B:        # PE32
            n_dirs_off, dirs_off = 92, 96
        elif magic == 0x20B:      # PE32+ (64 bit)
            n_dirs_off, dirs_off = 108, 112
        else:
            return None
        if _u32(opt, n_dirs_off) <= 2:
            return None
        res_rva, res_size = struct.unpack_from("<II", opt, dirs_off + 2 * 8)
        if not res_rva:
            return None
        sec = _read_at(f, pe_off + 24 + opt_size, 40 * n_sections)
        sections = [struct.unpack_from("<IIII", sec, 40 * i + 8) for i in range(n_sections)]

        def rva_to_off(rva: int) -> int:
            for vsize, vaddr, raw_size, raw_ptr in sections:
                if vaddr <= rva < vaddr + max(vsize, raw_size):
                    return raw_ptr + (rva - vaddr)
            raise ValueError("RVA ngoài các section")

        base = rva_to_off(res_rva)

        def entries(dir_rel: int) -> list[tuple[int, int]]:
            hdr = _read_at(f, base + dir_rel, 16)
            count = _u16(hdr, 12) + _u16(hdr, 14)
            if count > 4096:
                raise ValueError("thư mục tài nguyên bất thường")
            raw = _read_at(f, base + dir_rel + 16, 8 * count)
            return [struct.unpack_from("<II", raw, 8 * i) for i in range(count)]

        # Cấp 1: loại tài nguyên -> RT_VERSION; cấp 2: mã tài nguyên; cấp 3: ngôn ngữ
        node = next((off for name, off in entries(0) if name == RT_VERSION), None)
        for _ in range(2):
            if node is None or not node & 0x80000000:
                return None
            sub = entries(node & 0x7FFFFFFF)
            node = sub[0][1] if sub else None
        if node is None or node & 0x80000000:
            return None
        data_rva, data_size = struct.unpack_from("<II", _read_at(f, base + node, 8), 0)
        if not 0 < data_size <= _MAX_RESOURCE:
            return None
        return _read_at(f, rva_to_off(data_rva), data_size)


def _align4(n: int) -> int:
    return (n + 3) & ~3


def _block(blob: bytes, off: int):
    """Đọc một khối VS_VERSIONINFO: trả về (key, value_start, value_len_bytes, kiểu, block_end, children_start)."""
    length, value_len, vtype = struct.unpack_from("<HHH", blob, off)
    end = min(off + length, len(blob))
    k = off + 6
    key_end = k
    while key_end + 1 < end and blob[key_end:key_end + 2] != b"\0\0":
        key_end += 2
    key = blob[k:key_end].decode("utf-16-le", "replace")
    val_start = _align4(key_end + 2)
    val_bytes = value_len * 2 if vtype == 1 else value_len
    children = _align4(val_start + val_bytes)
    return key, val_start, val_bytes, end, children


def parse_version_strings(blob: bytes) -> dict[str, str]:
    """Lấy các cặp chuỗi (OriginalFilename, ProductName...) từ khối VS_VERSIONINFO."""
    out: dict[str, str] = {}
    try:
        key, _, _, root_end, child = _block(blob, 0)
        if key != "VS_VERSION_INFO":
            return out
        while child + 6 <= root_end:
            ckey, _, _, cend, tables = _block(blob, child)
            if cend <= child:
                break
            if ckey == "StringFileInfo":
                t = tables
                while t + 6 <= cend:
                    _, _, _, tend, s = _block(blob, t)
                    if tend <= t:
                        break
                    while s + 6 <= tend:
                        skey, vstart, _, send, _ = _block(blob, s)
                        if send <= s:
                            break
                        value = blob[vstart:send].decode("utf-16-le", "replace").split("\0")[0]
                        out.setdefault(skey, value.strip())
                        s = _align4(send)
                    t = _align4(tend)
            child = _align4(cend)
    except (struct.error, ValueError, IndexError):
        pass
    return out


def version_strings(path: str) -> dict[str, str]:
    """Bảng thông tin phiên bản của tệp; rỗng nếu không có hoặc không đọc được."""
    try:
        blob = _version_blob(path)
    except (OSError, ValueError, struct.error):
        return {}
    return parse_version_strings(blob) if blob else {}


def original_filename(path: str) -> Optional[str]:
    """``OriginalFilename`` viết thường (vd ``"charmap.exe"``), hoặc None."""
    name = version_strings(path).get("OriginalFilename", "").strip().lower()
    # Một số tệp ghi kèm hậu tố .mui hoặc đường dẫn: chỉ lấy tên tệp
    name = os.path.basename(name.replace("\\", "/"))
    if name.endswith(".mui"):
        name = name[:-4]
    return name or None


class OriginalNameCache:
    """Nhớ OriginalFilename theo (đường dẫn, kích thước, thời điểm sửa) để khỏi đọc lại."""

    def __init__(self):
        self._cache: dict[tuple, Optional[str]] = {}
        self._lock = threading.Lock()

    def get(self, path: str) -> Optional[str]:
        try:
            st = os.stat(path)
        except OSError:
            return None
        key = (os.path.normcase(path), st.st_size, st.st_mtime_ns)
        with self._lock:
            if key in self._cache:
                return self._cache[key]
        value = original_filename(path)
        with self._lock:
            self._cache[key] = value
        return value

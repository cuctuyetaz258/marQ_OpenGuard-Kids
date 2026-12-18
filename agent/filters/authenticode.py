"""Đọc chữ ký số Authenticode của tệp .exe trên Windows (chỉ dùng ctypes).

Vì sao cần? Tên tệp, mã SHA-256 và cả OriginalFilename đều có thể thay đổi (đổi tên,
bản cập nhật mới, hoặc tệp không ghi tên gốc). Nhưng tệp do một hãng phát hành thì được
hãng KÝ SỐ bằng chứng thư của mình; đổi tên tệp không làm thay đổi chữ ký, còn sửa nội
dung tệp thì chữ ký mất hiệu lực. Bộ kiểm soát ứng dụng dùng tên nhà phát hành trong chữ
ký (vd "Cloudflare, Inc.") để nhận ra ứng dụng VPN đã bị đổi tên.

Hai bước:

1. ``WinVerifyTrust`` (wintrust.dll): kiểm tra chữ ký còn hợp lệ không. KHÔNG lên mạng
   kiểm tra thu hồi chứng thư (WTD_REVOKE_NONE + WTD_CACHE_ONLY_URL_RETRIEVAL) để máy mất
   mạng không bị treo.
2. ``CryptQueryObject`` -> ``CryptMsgGetParam(CMSG_SIGNER_INFO_PARAM)`` ->
   ``CertFindCertificateInStore`` (theo Issuer + SerialNumber) -> ``CertGetNameStringW``:
   lấy tên hiển thị của người ký.

Tệp không ký, ký qua catalog (nhiều tệp hệ thống Windows), máy không phải Windows hoặc
lỗi bất kỳ -> trả ``None``. Không bao giờ ném lỗi ra ngoài.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class SignerInfo:
    valid: bool        # WinVerifyTrust trả về thành công
    publisher: str     # tên nhà phát hành (CN của chứng thư người ký)


# Đo thời gian để báo cáo ms/tệp (chỉ tính lần đọc thật, không tính lần lấy từ cache).
# "verified": số lần thật sự gọi WinVerifyTrust (bước băm lại cả tệp, tốn nhất).
stats = {"calls": 0, "total_s": 0.0, "verified": 0}
_stats_lock = threading.Lock()

_api = None            # các hàm Windows, nạp lười lần đầu dùng
_api_failed = False


def _load_api():
    """Nạp wintrust.dll/crypt32.dll và khai báo kiểu tham số. None nếu không được."""
    global _api, _api_failed
    if _api is not None or _api_failed:
        return _api
    if sys.platform != "win32":
        _api_failed = True
        return None
    try:
        import ctypes
        from ctypes import wintypes as wt

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD),
                        ("Data4", ctypes.c_ubyte * 8)]

        class WINTRUST_FILE_INFO(ctypes.Structure):
            _fields_ = [("cbStruct", wt.DWORD), ("pcwszFilePath", wt.LPCWSTR),
                        ("hFile", wt.HANDLE), ("pgKnownSubject", ctypes.POINTER(GUID))]

        class WINTRUST_DATA(ctypes.Structure):
            _fields_ = [("cbStruct", wt.DWORD), ("pPolicyCallbackData", ctypes.c_void_p),
                        ("pSIPClientData", ctypes.c_void_p), ("dwUIChoice", wt.DWORD),
                        ("fdwRevocationChecks", wt.DWORD), ("dwUnionChoice", wt.DWORD),
                        ("pFile", ctypes.POINTER(WINTRUST_FILE_INFO)),
                        ("dwStateAction", wt.DWORD), ("hWVTStateData", wt.HANDLE),
                        ("pwszURLReference", wt.LPWSTR), ("dwProvFlags", wt.DWORD),
                        ("dwUIContext", wt.DWORD), ("pSignatureSettings", ctypes.c_void_p)]

        class BLOB(ctypes.Structure):          # CRYPT_INTEGER_BLOB / CERT_NAME_BLOB
            _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

        class ALGID(ctypes.Structure):         # CRYPT_ALGORITHM_IDENTIFIER
            _fields_ = [("pszObjId", ctypes.c_char_p), ("Parameters", BLOB)]

        class BITBLOB(ctypes.Structure):       # CRYPT_BIT_BLOB
            _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
                        ("cUnusedBits", wt.DWORD)]

        class CMSG_SIGNER_INFO(ctypes.Structure):
            _fields_ = [("dwVersion", wt.DWORD), ("Issuer", BLOB), ("SerialNumber", BLOB),
                        ("HashAlgorithm", ALGID), ("HashEncryptionAlgorithm", ALGID),
                        ("EncryptedHash", BLOB), ("AuthAttrs", BLOB), ("UnauthAttrs", BLOB)]

        class CERT_INFO(ctypes.Structure):
            _fields_ = [("dwVersion", wt.DWORD), ("SerialNumber", BLOB),
                        ("SignatureAlgorithm", ALGID), ("Issuer", BLOB),
                        ("NotBefore", wt.FILETIME), ("NotAfter", wt.FILETIME),
                        ("Subject", BLOB), ("PKAlgorithm", ALGID), ("PublicKey", BITBLOB),
                        ("IssuerUniqueId", BITBLOB), ("SubjectUniqueId", BITBLOB),
                        ("cExtension", wt.DWORD), ("rgExtension", ctypes.c_void_p)]

        wintrust = ctypes.WinDLL("wintrust.dll")
        crypt32 = ctypes.WinDLL("crypt32.dll")

        wvt = wintrust.WinVerifyTrust
        wvt.argtypes = [wt.HWND, ctypes.POINTER(GUID), ctypes.c_void_p]
        wvt.restype = wt.LONG

        cqo = crypt32.CryptQueryObject
        cqo.argtypes = [wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.DWORD,
                        ctypes.POINTER(wt.DWORD), ctypes.POINTER(wt.DWORD),
                        ctypes.POINTER(wt.DWORD), ctypes.POINTER(ctypes.c_void_p),
                        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p)]
        cqo.restype = wt.BOOL

        gmp = crypt32.CryptMsgGetParam
        gmp.argtypes = [ctypes.c_void_p, wt.DWORD, wt.DWORD, ctypes.c_void_p,
                        ctypes.POINTER(wt.DWORD)]
        gmp.restype = wt.BOOL

        find = crypt32.CertFindCertificateInStore
        find.argtypes = [ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.DWORD, ctypes.c_void_p,
                         ctypes.c_void_p]
        find.restype = ctypes.c_void_p

        getname = crypt32.CertGetNameStringW
        getname.argtypes = [ctypes.c_void_p, wt.DWORD, wt.DWORD, ctypes.c_void_p,
                            wt.LPWSTR, wt.DWORD]
        getname.restype = wt.DWORD

        freectx = crypt32.CertFreeCertificateContext
        freectx.argtypes = [ctypes.c_void_p]
        freectx.restype = wt.BOOL
        closestore = crypt32.CertCloseStore
        closestore.argtypes = [ctypes.c_void_p, wt.DWORD]
        closestore.restype = wt.BOOL
        msgclose = crypt32.CryptMsgClose
        msgclose.argtypes = [ctypes.c_void_p]
        msgclose.restype = wt.BOOL

        _api = dict(ctypes=ctypes, wt=wt, GUID=GUID, WINTRUST_FILE_INFO=WINTRUST_FILE_INFO,
                    WINTRUST_DATA=WINTRUST_DATA, CMSG_SIGNER_INFO=CMSG_SIGNER_INFO,
                    CERT_INFO=CERT_INFO, wvt=wvt, cqo=cqo, gmp=gmp, find=find,
                    getname=getname, freectx=freectx, closestore=closestore,
                    msgclose=msgclose)
    except Exception:
        _api_failed = True
        _api = None
    return _api


# ---------------------------------------------------------------- hằng số Windows
_WTD_UI_NONE = 2
_WTD_REVOKE_NONE = 0
_WTD_CHOICE_FILE = 1
_WTD_STATEACTION_VERIFY = 1
_WTD_STATEACTION_CLOSE = 2
_WTD_REVOCATION_CHECK_NONE = 0x10
_WTD_CACHE_ONLY_URL_RETRIEVAL = 0x1000
_CERT_QUERY_OBJECT_FILE = 1
_CERT_QUERY_CONTENT_FLAG_PKCS7_SIGNED_EMBED = 1 << 10
_CERT_QUERY_FORMAT_FLAG_BINARY = 1 << 1
_CMSG_SIGNER_INFO_PARAM = 6
_ENCODING = 0x00000001 | 0x00010000           # X509_ASN_ENCODING | PKCS_7_ASN_ENCODING
_CERT_FIND_SUBJECT_CERT = 11 << 16            # CERT_COMPARE_SUBJECT_CERT << CERT_COMPARE_SHIFT
_CERT_NAME_SIMPLE_DISPLAY_TYPE = 4


def _verify(api, path: str) -> bool:
    """WinVerifyTrust: True nếu chữ ký nhúng trong tệp hợp lệ (không kiểm tra thu hồi qua mạng)."""
    ctypes = api["ctypes"]
    g = api["GUID"](0x00AAC56B, 0xCD44, 0x11D0,
                    (ctypes.c_ubyte * 8)(0x8C, 0xC2, 0x00, 0xC0, 0x4F, 0xC2, 0x95, 0xEE))
    fi = api["WINTRUST_FILE_INFO"]()
    fi.cbStruct = ctypes.sizeof(fi)
    fi.pcwszFilePath = path
    wd = api["WINTRUST_DATA"]()
    wd.cbStruct = ctypes.sizeof(wd)
    wd.dwUIChoice = _WTD_UI_NONE
    wd.fdwRevocationChecks = _WTD_REVOKE_NONE
    wd.dwUnionChoice = _WTD_CHOICE_FILE
    wd.pFile = ctypes.pointer(fi)
    wd.dwStateAction = _WTD_STATEACTION_VERIFY
    wd.dwProvFlags = _WTD_CACHE_ONLY_URL_RETRIEVAL | _WTD_REVOCATION_CHECK_NONE
    hwnd = ctypes.c_void_p(-1).value             # INVALID_HANDLE_VALUE: không có người dùng tương tác
    try:
        status = api["wvt"](hwnd, ctypes.byref(g), ctypes.byref(wd))
    finally:
        wd.dwStateAction = _WTD_STATEACTION_CLOSE  # giải phóng dữ liệu trạng thái
        api["wvt"](hwnd, ctypes.byref(g), ctypes.byref(wd))
    return status == 0


def _publisher(api, path: str) -> Optional[str]:
    """Tên hiển thị người ký trong chữ ký nhúng; None nếu tệp không có chữ ký nhúng."""
    ctypes, wt = api["ctypes"], api["wt"]
    enc, ctype, fmt = wt.DWORD(), wt.DWORD(), wt.DWORD()
    store, msg = ctypes.c_void_p(), ctypes.c_void_p()
    ok = api["cqo"](_CERT_QUERY_OBJECT_FILE, ctypes.c_wchar_p(path),
                    _CERT_QUERY_CONTENT_FLAG_PKCS7_SIGNED_EMBED, _CERT_QUERY_FORMAT_FLAG_BINARY,
                    0, ctypes.byref(enc), ctypes.byref(ctype), ctypes.byref(fmt),
                    ctypes.byref(store), ctypes.byref(msg), None)
    if not ok:
        return None
    cert = None
    try:
        size = wt.DWORD(0)
        if not api["gmp"](msg, _CMSG_SIGNER_INFO_PARAM, 0, None, ctypes.byref(size)) or not size.value:
            return None
        buf = ctypes.create_string_buffer(size.value)
        if not api["gmp"](msg, _CMSG_SIGNER_INFO_PARAM, 0, buf, ctypes.byref(size)):
            return None
        si = ctypes.cast(buf, ctypes.POINTER(api["CMSG_SIGNER_INFO"])).contents
        ci = api["CERT_INFO"]()
        ci.Issuer = si.Issuer
        ci.SerialNumber = si.SerialNumber
        cert = api["find"](store, _ENCODING, 0, _CERT_FIND_SUBJECT_CERT, ctypes.byref(ci), None)
        if not cert:
            return None
        n = api["getname"](cert, _CERT_NAME_SIMPLE_DISPLAY_TYPE, 0, None, None, 0)
        if n <= 1:
            return None
        name = ctypes.create_unicode_buffer(n)
        api["getname"](cert, _CERT_NAME_SIMPLE_DISPLAY_TYPE, 0, None, name, n)
        return name.value.strip() or None
    finally:
        if cert:
            api["freectx"](cert)
        if store:
            api["closestore"](store, 0)
        if msg:
            api["msgclose"](msg)


def signer_info(path: str, verify_publishers: Optional[set] = None) -> Optional[SignerInfo]:
    """Thông tin người ký của tệp (chỉ Windows). Không ký/ký catalog/lỗi -> None.

    ``verify_publishers`` (tùy chọn, tên viết thường): chỉ gọi WinVerifyTrust khi người ký
    thuộc tập này; người ký khác trả ``valid=False`` (nghĩa là KHÔNG kiểm tra vì không cần).
    Bộ kiểm soát dùng để khỏi băm lại mọi tệp .exe đang chạy.
    """
    api = _load_api()
    if api is None or not path:
        return None
    t0 = time.perf_counter()
    try:
        publisher = _publisher(api, path)
        if publisher is None:
            return None
        if verify_publishers is not None and publisher.lower() not in verify_publishers:
            return SignerInfo(valid=False, publisher=publisher)
        with _stats_lock:
            stats["verified"] += 1
        return SignerInfo(valid=_verify(api, path), publisher=publisher)
    except Exception:
        return None
    finally:
        with _stats_lock:
            stats["calls"] += 1
            stats["total_s"] += time.perf_counter() - t0


class SignerCache:
    """Nhớ kết quả signer_info theo (đường dẫn, kích thước, thời điểm sửa)."""

    def __init__(self, verify_publishers: Optional[set] = None):
        self._cache: dict[tuple, Optional[SignerInfo]] = {}
        self._lock = threading.Lock()
        self.verify_publishers = verify_publishers

    def get(self, path: str) -> Optional[SignerInfo]:
        try:
            st = os.stat(path)
        except OSError:
            return None
        key = (os.path.normcase(path), st.st_size, st.st_mtime_ns)
        with self._lock:
            if key in self._cache:
                return self._cache[key]
        value = signer_info(path, self.verify_publishers)
        with self._lock:
            self._cache[key] = value
        return value


if __name__ == "__main__":       # python -m agent.filters.authenticode <tệp> ...
    for p in sys.argv[1:]:
        print(p, "->", signer_info(p))

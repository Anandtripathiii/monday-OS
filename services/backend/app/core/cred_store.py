from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import json
import os
import platform
from typing import Any

_TEST_MEMORY_VAULT: dict[str, str] = {}
CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2


class _CREDENTIALW(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD),
        ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME),
        ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


def _target_key(name: str) -> str:
    clean = name.strip().replace("\\", "/")
    return f"MONDAY/{clean}"


def _write_win_raw(key: str, raw: bytes, username: str) -> bool:
    advapi32 = ctypes.windll.advapi32
    advapi32.CredWriteW.argtypes = [ctypes.POINTER(_CREDENTIALW), wintypes.DWORD]
    advapi32.CredWriteW.restype = wintypes.BOOL
    buf = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw) if raw else (ctypes.c_ubyte * 1)()
    cred = _CREDENTIALW(
        Flags=0,
        Type=CRED_TYPE_GENERIC,
        TargetName=key,
        Comment="MONDAY encrypted desktop token",
        CredentialBlobSize=len(raw),
        CredentialBlob=buf,
        Persist=CRED_PERSIST_LOCAL_MACHINE,
        AttributeCount=0,
        Attributes=None,
        TargetAlias=None,
        UserName=username,
    )
    return bool(advapi32.CredWriteW(ctypes.byref(cred), 0))


def _read_win_raw(key: str) -> bytes | None:
    advapi32 = ctypes.windll.advapi32
    advapi32.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(_CREDENTIALW))]
    advapi32.CredReadW.restype = wintypes.BOOL
    advapi32.CredFree.argtypes = [ctypes.c_void_p]

    pcred = ctypes.POINTER(_CREDENTIALW)()
    ok = advapi32.CredReadW(key, CRED_TYPE_GENERIC, 0, ctypes.byref(pcred))
    if not ok or not pcred:
        return None
    try:
        size = pcred.contents.CredentialBlobSize
        if size <= 0 or not pcred.contents.CredentialBlob:
            return b""
        return bytes(ctypes.cast(pcred.contents.CredentialBlob, ctypes.POINTER(ctypes.c_ubyte * size)).contents)
    finally:
        advapi32.CredFree(pcred)


def _delete_win_raw(key: str) -> bool:
    advapi32 = ctypes.windll.advapi32
    advapi32.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    advapi32.CredDeleteW.restype = wintypes.BOOL
    return bool(advapi32.CredDeleteW(key, CRED_TYPE_GENERIC, 0))


_WIN_CHUNK_BYTES = 1800  # Safely under Windows CRED_MAX_CREDENTIAL_BLOB_SIZE (2560 bytes)
_CHUNK_HEADER_PREFIX = "__monday_chunks__:"


def store_secret(name: str, value: str, username: str = "monday-user") -> bool:
    """Store sensitive auth tokens encrypted in Windows Credential Manager (never DB/logs/URLs)."""
    key = _target_key(name)
    if os.getenv("PYTEST_CURRENT_TEST") or platform.system() != "Windows":
        _TEST_MEMORY_VAULT[key] = value
        return True

    utf8_raw = value.encode("utf-8")
    # Small values stay UTF-16-LE for backward compatibility; larger blobs store compact chunked UTF-8.
    if len(value.encode("utf-16-le")) <= 2200:
        return _write_win_raw(key, value.encode("utf-16-le"), username)

    tagged = b"__u8__:" + utf8_raw
    if len(tagged) <= 2200:
        return _write_win_raw(key, tagged, username)

    chunks = [tagged[i:i + _WIN_CHUNK_BYTES] for i in range(0, len(tagged), _WIN_CHUNK_BYTES)]
    for idx, ch in enumerate(chunks):
        if not _write_win_raw(f"{key}__c{idx}", ch, username):
            return False
    header = f"{_CHUNK_HEADER_PREFIX}{len(chunks)}".encode("utf-8")
    return _write_win_raw(key, header, username)


def read_secret(name: str) -> str | None:
    key = _target_key(name)
    if os.getenv("PYTEST_CURRENT_TEST") or platform.system() != "Windows":
        return _TEST_MEMORY_VAULT.get(key)

    raw = _read_win_raw(key)
    if raw is None:
        return None
    if raw.startswith(_CHUNK_HEADER_PREFIX.encode("utf-8")):
        try:
            count = int(raw.decode("utf-8").split(":", 1)[1])
            combined = b"".join(_read_win_raw(f"{key}__c{i}") or b"" for i in range(count))
            if combined.startswith(b"__u8__:"):
                return combined[7:].decode("utf-8", errors="ignore")
            return combined.decode("utf-8", errors="ignore")
        except Exception:
            return None
    if raw.startswith(b"__u8__:"):
        return raw[7:].decode("utf-8", errors="ignore")
    return raw.decode("utf-16-le", errors="ignore")


def delete_secret(name: str) -> bool:
    key = _target_key(name)
    if os.getenv("PYTEST_CURRENT_TEST") or platform.system() != "Windows":
        return _TEST_MEMORY_VAULT.pop(key, None) is not None

    raw = _read_win_raw(key)
    if raw and raw.startswith(_CHUNK_HEADER_PREFIX.encode("utf-8")):
        try:
            count = int(raw.decode("utf-8").split(":", 1)[1])
            for i in range(count):
                _delete_win_raw(f"{key}__c{i}")
        except Exception:
            pass
    return _delete_win_raw(key)


def store_json_secret(name: str, payload: dict[str, Any], username: str = "monday-user") -> bool:
    return store_secret(name, json.dumps(payload, ensure_ascii=False), username=username)


def read_json_secret(name: str) -> dict[str, Any] | None:
    raw = read_secret(name)
    if not raw:
        return None
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def wipe_all_known_secrets() -> int:
    keys = [
        "google_oauth",
        "gmail_oauth",
        "outlook_oauth",
        "cloud_api_key",
        "account_session",
    ]
    count = 0
    for k in keys:
        if delete_secret(k):
            count += 1
    return count

"""Generic credentials of the Windows Credential Manager, through ``advapi32`` and ``ctypes``.

Stdlib only (ADR-073, option 2): ``CredReadW``, ``CredWriteW``, ``CredDeleteW`` and ``CredFree``.
The functions come through a ``CredApi``, so that a fake serves the tests on Linux; the real one is
loaded on Windows only.

A_VERIFIER: the signatures, the ``CREDENTIALW`` layout and the constants below are written from
``wincred.h`` as remembered (Microsoft's pages could not be read from the session). They hold
until the Windows round trip of ``tests/test_audit_keyed.py`` passes on the user's PC:
- ``BOOL CredReadW(LPCWSTR TargetName, DWORD Type, DWORD Flags, PCREDENTIALW *Credential)``;
- ``BOOL CredWriteW(PCREDENTIALW Credential, DWORD Flags)``;
- ``BOOL CredDeleteW(LPCWSTR TargetName, DWORD Type, DWORD Flags)``;
- ``void CredFree(PVOID Buffer)``;
- ``CRED_TYPE_GENERIC`` = 1, ``CRED_PERSIST_LOCAL_MACHINE`` = 2, ``ERROR_NOT_FOUND`` = 1168,
  ``CRED_MAX_CREDENTIAL_BLOB_SIZE`` = 5 × 512.
"""

from __future__ import annotations

import ctypes
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final

CRED_TYPE_GENERIC: Final = 1
CRED_PERSIST_LOCAL_MACHINE: Final = 2
ERROR_NOT_FOUND: Final = 1168
CRED_MAX_CREDENTIAL_BLOB_SIZE: Final = 5 * 512


class CredentialError(Exception):
    """The Credential Manager refused a request (its Win32 error code, never a value)."""


class FILETIME(ctypes.Structure):
    _fields_ = (("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32))


class CREDENTIALW(ctypes.Structure):
    _fields_ = (
        ("Flags", ctypes.c_uint32),
        ("Type", ctypes.c_uint32),
        ("TargetName", ctypes.c_wchar_p),
        ("Comment", ctypes.c_wchar_p),
        ("LastWritten", FILETIME),
        ("CredentialBlobSize", ctypes.c_uint32),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", ctypes.c_uint32),
        ("AttributeCount", ctypes.c_uint32),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", ctypes.c_wchar_p),
        ("UserName", ctypes.c_wchar_p),
    )


PCREDENTIALW = ctypes.POINTER(CREDENTIALW)


@dataclass(frozen=True)
class CredApi:
    """The four functions, as ctypes calls them, and the thread's last Win32 error."""

    read: Callable[[str, int, int, Any], int]  # CredReadW(target, type, flags, PCREDENTIALW*)
    write: Callable[[Any, int], int]  # CredWriteW(PCREDENTIALW, flags)
    delete: Callable[[str, int, int], int]  # CredDeleteW(target, type, flags)
    free: Callable[[Any], None]  # CredFree(buffer)
    last_error: Callable[[], int]


def advapi32() -> CredApi:
    """The real functions (Windows only)."""
    if sys.platform != "win32":
        raise CredentialError("Gestionnaire d'identification : Windows seulement")
    dll = ctypes.WinDLL("advapi32", use_last_error=True)
    read = dll.CredReadW
    read.argtypes = (
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.POINTER(PCREDENTIALW),
    )
    read.restype = ctypes.c_int
    write = dll.CredWriteW
    write.argtypes = (PCREDENTIALW, ctypes.c_uint32)
    write.restype = ctypes.c_int
    delete = dll.CredDeleteW
    delete.argtypes = (ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32)
    delete.restype = ctypes.c_int
    free = dll.CredFree
    free.argtypes = (ctypes.c_void_p,)
    free.restype = None
    return CredApi(read, write, delete, free, ctypes.get_last_error)


def read_generic(target: str, *, api: CredApi | None = None) -> bytes | None:
    """The blob of the generic credential ``target``; ``None`` when there is none."""
    calls = api if api is not None else advapi32()
    found = PCREDENTIALW()
    if not calls.read(target, CRED_TYPE_GENERIC, 0, ctypes.pointer(found)):
        error = calls.last_error()
        if error == ERROR_NOT_FOUND:
            return None
        raise CredentialError(f"CredReadW : erreur Win32 {error}")
    try:
        credential = found.contents
        size = int(credential.CredentialBlobSize)
        if size > CRED_MAX_CREDENTIAL_BLOB_SIZE:
            raise CredentialError("CredReadW : identifiant trop long")
        return ctypes.string_at(credential.CredentialBlob, size) if size else b""
    finally:
        calls.free(found)


def write_generic(
    target: str,
    blob: bytes,
    *,
    user: str,
    persist: int = CRED_PERSIST_LOCAL_MACHINE,
    api: CredApi | None = None,
) -> None:
    """Creates or replaces the generic credential ``target`` (the former blob is gone)."""
    if len(blob) > CRED_MAX_CREDENTIAL_BLOB_SIZE:
        raise CredentialError("identifiant trop long")
    calls = api if api is not None else advapi32()
    buffer = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
    credential = CREDENTIALW()
    credential.Type = CRED_TYPE_GENERIC
    credential.TargetName = target
    credential.CredentialBlobSize = len(blob)
    credential.CredentialBlob = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte))
    credential.Persist = persist
    credential.UserName = user
    try:
        if not calls.write(ctypes.pointer(credential), 0):
            raise CredentialError(f"CredWriteW : erreur Win32 {calls.last_error()}")
    finally:
        ctypes.memset(buffer, 0, len(blob))  # our copy of the secret


def delete_generic(target: str, *, api: CredApi | None = None) -> bool:
    """Deletes the generic credential ``target``; ``False`` when there was none."""
    calls = api if api is not None else advapi32()
    if calls.delete(target, CRED_TYPE_GENERIC, 0):
        return True
    error = calls.last_error()
    if error == ERROR_NOT_FOUND:
        return False
    raise CredentialError(f"CredDeleteW : erreur Win32 {error}")

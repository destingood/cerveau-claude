"""The key file of the bridge's keyed digests on Linux and macOS (B362, ADR-077).

One backend per platform: on Windows the key lives in the Credential Manager (``wincred``);
``core.audit.keyed.default_store`` imports this module on the other systems only. It imports on
Windows all the same (``pwd`` and ``os.getuid`` are reached at call time), but nothing there calls
it, and its tests run on POSIX only, like the real round trip of ``wincred`` on Windows only.

Stdlib only: like ``core.audit.keyed``, it imports under ``python -I -S``.
"""

from __future__ import annotations

import os
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from core.audit.keyed import MALFORMED, MISSING, AuditKey, AuditKeyError

# The key file is opened without following a link and without blocking on a FIFO (POSIX only).
_OPEN_FLAGS: Final = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)


def account_home() -> Path:
    """The account's home from the account database: ``HOME`` is not read (D1). POSIX only."""
    import pwd

    try:
        entry = pwd.getpwuid(os.getuid())
    except KeyError:
        raise AuditKeyError(
            "compte sans entrée dans la base des comptes : clé introuvable"
        ) from None
    return Path(entry.pw_dir)


def default_key_path() -> Path:
    """``~/.config/cerveau/audit.key``; no environment variable moves it (D1)."""
    return account_home() / ".config" / "cerveau" / "audit.key"


def _too_open(mode: int) -> bool:
    return bool(stat.S_IMODE(mode) & 0o077)


@dataclass(frozen=True)
class FileKeyStore:
    """The key file (Linux, macOS): a regular file with one name, 0600, in a 0700 directory, both
    the user's, no link."""

    path: Path

    def exists(self) -> bool:
        return os.path.lexists(self.path)

    def _check_directory(self) -> None:
        info = os.lstat(self.path.parent)
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            raise AuditKeyError("dossier de la clé d'empreinte refusé : pas un dossier à vous")
        if _too_open(info.st_mode):
            raise AuditKeyError(
                "dossier de la clé d'empreinte ouvert au groupe ou aux autres : chmod 700"
            )

    def load(self) -> AuditKey:
        try:
            self._check_directory()
            fd = os.open(self.path, _OPEN_FLAGS)
        except FileNotFoundError:
            raise AuditKeyError(MISSING) from None
        except OSError as exc:
            raise AuditKeyError(f"clé d'empreinte illisible ({type(exc).__name__})") from None
        with os.fdopen(fd, "rb") as handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
                raise AuditKeyError("fichier de la clé d'empreinte refusé : pas un fichier à vous")
            if info.st_nlink != 1:
                raise AuditKeyError("fichier de la clé d'empreinte refusé : il a un autre nom")
            if _too_open(info.st_mode):
                raise AuditKeyError(
                    "fichier de la clé d'empreinte lisible par le groupe ou les autres : chmod 600"
                )
            data = handle.read(256)
        try:
            text = data.decode("ascii")
        except UnicodeDecodeError:
            raise AuditKeyError(MALFORMED) from None
        return AuditKey.from_text(text)

    def save(self, key: AuditKey) -> None:
        """Written whole then moved over the former file, which is gone (D3); the folder is synced
        so that the move survives a power cut."""
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._check_directory()
        tmp = self.path.with_name(f".{self.path.name}.{uuid.uuid4().hex}.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(key.to_text().encode("ascii"))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        folder = os.open(self.path.parent, os.O_RDONLY)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)

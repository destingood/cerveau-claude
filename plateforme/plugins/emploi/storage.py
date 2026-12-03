"""Where the ``cv`` tool writes, and how (ADR-078, review of PR1).

- Folders under ``var/emploi/`` are the user's alone (0700) and files are 0600, set explicitly so
  that a permissive umask changes nothing (on Windows, the folder's ACL applies).
- No link is followed: every component from ``var/`` down to the file is refused if it is a
  symbolic link, and the PDF goes to a fresh file opened with ``O_CREAT | O_EXCL | O_NOFOLLOW``
  (where the system has it), flushed to disk, then renamed over the target.
- A local key, 32 random bytes created once under ``var/emploi/`` (0600), keys every digest the
  tool returns: the output folder (from the request and the profile) and each PDF. A plain SHA-256
  of identity-bearing bytes would let anyone holding a guess confirm it; a keyed one does not.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import os
import secrets
from pathlib import Path

from core.emploi.profile import OUTPUT_DIR

KEY_FILE = OUTPUT_DIR.parent / ".cle-locale"
KEY_BYTES = 32
DIR_MODE = 0o700
FILE_MODE = 0o600
NO_FOLLOW = getattr(os, "O_NOFOLLOW", 0)
LINK_REFUSED = "lien symbolique refusé sous var/emploi/ : rien n'est écrit"


class StorageError(Exception):
    """A write would leave var/emploi/ or be readable by others; the message names no value."""


def is_link(path: Path) -> bool:
    """A symbolic link, or a Windows junction (``Path.is_junction``, Python 3.12+), which
    ``is_symlink`` does not report and which leads elsewhere all the same (review of PR3)."""
    junction = getattr(path, "is_junction", None)
    return path.is_symlink() or bool(junction is not None and junction())


def refuse_links(home: Path, path: Path) -> None:
    """Every component of ``path`` below ``home`` (``var/`` included) must not be a link."""
    place = home
    for part in path.relative_to(home).parts:
        place = place / part
        if is_link(place):
            raise StorageError(LINK_REFUSED)


def private_folder(home: Path, folder: Path) -> Path:
    """``folder`` under ``var/emploi/``, created; the emploi folders on the way set to 0700."""
    if not folder.is_relative_to(home / OUTPUT_DIR.parent):
        raise StorageError("dossier hors de var/emploi/ : rien n'est écrit")
    refuse_links(home, folder)
    folder.mkdir(parents=True, exist_ok=True, mode=DIR_MODE)
    refuse_links(home, folder)  # a link planted while the folders were made
    emploi = home / OUTPUT_DIR.parent
    place = folder
    while place != emploi.parent:
        os.chmod(place, DIR_MODE)
        place = place.parent
    return folder


def _create(path: Path, data: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | NO_FOLLOW, FILE_MODE)
    with os.fdopen(descriptor, "wb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
    os.chmod(path, FILE_MODE)


def create_new(path: Path, data: bytes) -> None:
    """A new file (0600) holding ``data``; ``FileExistsError`` when the path exists, as a link
    too (the offers database, ADR-080)."""
    _create(path, data)


def local_key(home: Path) -> bytes:
    """The local key, created once (0600); a key that is not 32 bytes is refused."""
    path = home / KEY_FILE
    private_folder(home, path.parent)
    refuse_links(home, path)
    if not path.exists():
        with contextlib.suppress(FileExistsError):  # another call made it first
            _create(path, secrets.token_bytes(KEY_BYTES))
    key = path.read_bytes()
    if len(key) != KEY_BYTES:
        raise StorageError("clé locale illisible sous var/emploi/ : la supprimer pour la refaire")
    return key


def keyed(key: bytes, data: bytes) -> str:
    return "hmac-sha256:" + hmac.new(key, data, hashlib.sha256).hexdigest()


def write_private(home: Path, target: Path, data: bytes) -> None:
    """``data`` at ``target`` (0600), through a fresh file renamed over it: no link followed."""
    refuse_links(home, target)
    partial = target.with_name(f".{target.name}.{secrets.token_hex(8)}.partiel")
    try:
        _create(partial, data)
        os.replace(partial, target)
    finally:
        with contextlib.suppress(FileNotFoundError):
            partial.unlink()


__all__ = [
    "DIR_MODE",
    "FILE_MODE",
    "KEY_FILE",
    "StorageError",
    "create_new",
    "is_link",
    "keyed",
    "local_key",
    "private_folder",
    "refuse_links",
    "write_private",
]

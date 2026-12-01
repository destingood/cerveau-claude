"""Keyed (HMAC-SHA256) digests for the MCP bridge's audit entries (B362, ADR-077).

A plain SHA-256 of a short value (a name, an amount, an IBAN) is confirmed by whoever guesses the
value: the journal lies in the project, which Claude Code reads. A digest keyed by a secret that
never enters the repository, the journal or a prompt (R6) proves the same thing to whoever holds
the key, the user, and nothing to anyone else.

- The key: 32 random bytes. On Windows, a generic credential of the Credential Manager
  (``CERVEAU/audit-key``, raw blob); elsewhere, the file ``~/.config/cerveau/audit.key``, mode
  0600 in a 0700 directory, one line ``cerveau-audit-key:v1:<base64url>``. The home directory comes
  from the account database, never from an environment variable: a key path that Claude Code
  could choose would be a key it knows (D1).
- Its ID: ``HMAC(key, "cerveau/audit-key-id/v1")``, 16 hex characters, shown and journaled
  instead of the key, which is never shown (D4).
- A digest: ``HMAC(key, "cerveau/<domain>/v2" NUL <nonce> <canonical JSON of the value>)``, stored
  as ``hmac-sha256:<key ID>:<nonce, 32 hex>:<64 hex>``. The nonce, 16 random bytes drawn for each
  digest, makes the bridge useless as an oracle: Claude Code can have any value digested (a
  refused call is journaled too), but the digest it obtains never equals a past entry's. Whoever
  holds the key still checks a candidate value against one entry, with that entry's nonce
  (``Digester.matches``); the same value is no longer linkable across entries.
- Domains are a closed set: without separation, the digest of a chosen number taken as a call
  argument would be a valid proof of a user's figure (``user-figure``, B360).
- ``PLAIN_SHA256`` keeps the former behaviour (``sha256:<64 hex>``) for the orchestrator (D2).

Stdlib only: like ``chain``, it imports under ``python -I -S``.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import stat
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, Literal, Protocol

from core.audit.chain import AuditError, AuditJournal

KEY_BYTES: Final = 32
KEY_ID_CHARS: Final = 16
NONCE_BYTES: Final = 16
AUDIT_KEY_TARGET: Final = "CERVEAU/audit-key"  # Credential Manager target (Windows)
AUDIT_KEY_USER: Final = "cerveau"
KEY_FILE_PREFIX: Final = "cerveau-audit-key:v1:"
ENROLL_PREFIX: Final = "audit-key-"  # request_id of an enrolment's CONFIG_CHANGE entry
Domain = Literal["bridge-argument", "proposal-summary", "user-figure"]
# user-figure is reserved for B360 (the user's own figures) and unused so far.
DOMAINS: Final = frozenset({"bridge-argument", "proposal-summary", "user-figure"})
PLAIN_PREFIX: Final = "sha256:"
KEYED_PREFIX: Final = "hmac-sha256:"
KEYED_DIGEST = re.compile(r"hmac-sha256:([0-9a-f]{16}):([0-9a-f]{32}):([0-9a-f]{64})")
_KEY_LINE = re.compile(r"cerveau-audit-key:v1:([A-Za-z0-9_-]{43})\n?")
_KEY_ID_LABEL: Final = b"cerveau/audit-key-id/v1"
# The key file is opened without following a link and without blocking on a FIFO (POSIX only).
_OPEN_FLAGS: Final = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
MISSING = "clé d'empreinte absente"
MALFORMED = "fichier de clé d'empreinte mal formé"


class AuditKeyError(Exception):
    """The key is absent, malformed, too open, or not the one enrolled: the bridge cannot start.

    Its message never carries key material."""


class AuditKey:
    """32 secret bytes. Never printed: ``repr`` and ``str`` give the key ID only."""

    __slots__ = ("_secret",)

    def __init__(self, secret: bytes) -> None:
        if not isinstance(secret, bytes) or len(secret) != KEY_BYTES:
            raise AuditKeyError(f"clé d'empreinte invalide : {KEY_BYTES} octets attendus")
        self._secret = secret

    @classmethod
    def generate(cls) -> AuditKey:
        return cls(secrets.token_bytes(KEY_BYTES))

    @classmethod
    def from_text(cls, text: str) -> AuditKey:
        """The file form; anything else, padding or a non-canonical encoding included, refused.

        The pattern allows the base64url alphabet only, so decoding cannot fail; a character whose
        unused low bits are set decodes, but does not encode back the same, and is refused."""
        match = _KEY_LINE.fullmatch(text)
        if match is None:
            raise AuditKeyError(MALFORMED)
        encoded = match.group(1)
        key = cls(base64.urlsafe_b64decode(encoded + "="))
        if key.to_text().strip() != KEY_FILE_PREFIX + encoded:
            raise AuditKeyError(MALFORMED)
        return key

    def to_text(self) -> str:
        encoded = base64.urlsafe_b64encode(self._secret).decode("ascii").rstrip("=")
        return f"{KEY_FILE_PREFIX}{encoded}\n"

    def raw(self) -> bytes:
        """The bytes, for a store only."""
        return self._secret

    @property
    def key_id(self) -> str:
        return hmac.new(self._secret, _KEY_ID_LABEL, hashlib.sha256).hexdigest()[:KEY_ID_CHARS]

    def mac(self, data: bytes) -> str:
        return hmac.new(self._secret, data, hashlib.sha256).hexdigest()

    def __repr__(self) -> str:
        return f"AuditKey(key_id={self.key_id})"

    __str__ = __repr__


def value_json(value: Any) -> bytes:
    """The canonical JSON a digest covers: sorted keys, no spaces, UTF-8, ``str`` for the rest."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str
    ).encode("utf-8")


@dataclass(frozen=True)
class Digester:
    """What a journal entry keeps of a value: keyed with a key, plain SHA-256 without one."""

    key: AuditKey | None = field(default=None, repr=False)

    @property
    def key_id(self) -> str | None:
        return None if self.key is None else self.key.key_id

    def digest(self, domain: Domain, value: Any, *, nonce: bytes | None = None) -> str:
        """A new digest of ``value``; keyed, it draws a fresh nonce unless one is given (to check
        a candidate against an entry, ``matches``)."""
        if domain not in DOMAINS:
            raise ValueError(f"domaine d'empreinte inconnu : {domain!r}")
        data = value_json(value)
        if self.key is None:
            return PLAIN_PREFIX + hashlib.sha256(data).hexdigest()
        salt = secrets.token_bytes(NONCE_BYTES) if nonce is None else nonce
        if len(salt) != NONCE_BYTES:
            raise ValueError(f"nonce de {NONCE_BYTES} octets attendu")
        label = b"cerveau/" + domain.encode("ascii") + b"/v2\x00"
        mac = self.key.mac(label + salt + data)
        return f"{KEYED_PREFIX}{self.key.key_id}:{salt.hex()}:{mac}"

    def matches(self, domain: Domain, value: Any, digest: str) -> bool:
        """Whether ``digest``, read in one journal entry, is that of ``value``: how the user, who
        holds the key, checks a candidate value when he replays an incident (ADR-077)."""
        if self.key is None:
            return hmac.compare_digest(self.digest(domain, value), digest)
        found = KEYED_DIGEST.fullmatch(digest)
        if found is None or found.group(1) != self.key.key_id:
            return False
        expected = self.digest(domain, value, nonce=bytes.fromhex(found.group(2)))
        return hmac.compare_digest(expected, digest)


PLAIN_SHA256: Final = Digester()


# --- stores -------------------------------------------------------------------------------------


class KeyStore(Protocol):
    def exists(self) -> bool: ...

    def load(self) -> AuditKey: ...

    def save(self, key: AuditKey) -> None: ...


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


@dataclass(frozen=True)
class CredentialStore:
    """A generic credential of the Windows Credential Manager, ``CRED_PERSIST_LOCAL_MACHINE``.

    ``api``: the advapi32 functions; a fake in the tests (``core.keystore.wincred.CredApi``)."""

    target: str = AUDIT_KEY_TARGET
    api: Any = None

    def _read(self) -> bytes | None:
        from core.keystore import wincred

        try:
            return wincred.read_generic(self.target, api=self.api)
        except wincred.CredentialError as exc:
            raise AuditKeyError(f"Gestionnaire d'identification : {exc}") from None

    def exists(self) -> bool:
        return self._read() is not None

    def load(self) -> AuditKey:
        blob = self._read()
        if blob is None:
            raise AuditKeyError(MISSING)
        return AuditKey(blob)

    def save(self, key: AuditKey) -> None:
        """Replaces the former credential of the same target, which is gone (D3)."""
        from core.keystore import wincred

        try:
            wincred.write_generic(self.target, key.raw(), user=AUDIT_KEY_USER, api=self.api)
        except wincred.CredentialError as exc:
            raise AuditKeyError(f"Gestionnaire d'identification : {exc}") from None


def default_store() -> KeyStore:
    """The platform's store. The tests replace this lookup: no test ever reads a real key."""
    if sys.platform == "win32":
        return CredentialStore()
    return FileKeyStore(default_key_path())


def load_audit_key(store: KeyStore | None = None) -> AuditKey:
    return (store if store is not None else default_store()).load()


# --- enrolment ----------------------------------------------------------------------------------


def record_enrolment(journal: AuditJournal, key: AuditKey, *, rotated: bool) -> None:
    """The ``CONFIG_CHANGE`` of an enrolment: its kind and the key ID, never the key (D4, D5)."""
    journal.append(
        actor="owner",
        event="CONFIG_CHANGE",
        request_id=f"{ENROLL_PREFIX}{uuid.uuid4().hex[:16]}",
        payload={"audit_key": "rotated" if rotated else "enrolled", "key_id": key.key_id},
    )


def enrolled_key_id(journal: AuditJournal) -> str | None:
    """The key ID of the latest enrolment in ``journal``, ``None`` without one.

    The bridge reads it in the journal it writes to (``default_journal_path``, which
    ``CERVEAU_AUDIT_JOURNAL`` moves for the bridge and ``cerveau audit enroll`` alike)."""
    try:
        found = journal.payloads(actor="owner", event="CONFIG_CHANGE", request_prefix=ENROLL_PREFIX)
    except AuditError as exc:
        raise AuditKeyError(f"enrôlement de la clé d'empreinte illisible : {exc}") from None
    ids = [
        payload["key_id"]
        for payload in found
        if isinstance(payload, dict) and "audit_key" in payload and "key_id" in payload
    ]
    return str(ids[-1]) if ids else None


def bridge_digester(journal: AuditJournal, store: KeyStore | None = None) -> Digester:
    """The bridge's digester: the stored key, if it is the one enrolled last in ``journal`` (D5)."""
    key = load_audit_key(store)
    enrolled = enrolled_key_id(journal)
    if enrolled is None:
        raise AuditKeyError("aucun enrôlement de la clé d'empreinte au journal d'audit")
    if enrolled != key.key_id:
        raise AuditKeyError(
            f"clé d'empreinte {key.key_id} différente de la dernière enrôlée ({enrolled})"
        )
    return Digester(key)

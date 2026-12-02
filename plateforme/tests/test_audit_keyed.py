"""Keyed digests of the bridge's journal and their key stores (B362, ADR-077).

No test reads a real key: ``conftest`` replaces the store lookup with one that refuses, and each
test builds its key (``bytes(range(32))``) or its store under ``tmp_path``. The Windows round trip
uses a throwaway Credential Manager target, deleted afterwards.
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

import pytest

from core.audit import AuditJournal, keyed, verify
from core.audit.keyed import (
    DOMAINS,
    KEYED_DIGEST,
    PLAIN_SHA256,
    AuditKey,
    AuditKeyError,
    CredentialStore,
    Digester,
    bridge_digester,
    load_audit_key,
    record_enrolment,
)
from core.keystore import posixfile, wincred
from core.keystore.posixfile import FileKeyStore

ROOT = Path(__file__).resolve().parents[1]
TEST_KEY = AuditKey(bytes(range(32)))
OTHER_KEY = AuditKey(bytes(range(1, 33)))
# The key file is the POSIX backend (ADR-077): its tests run there only, as the real Credential
# Manager round trip runs on Windows only. Everything else runs on both.
POSIX = pytest.mark.skipif(sys.platform == "win32", reason="droits Unix")
# Taken at import, before conftest replaces it: only ever called to build a store, not to read.
REAL_DEFAULT_STORE = keyed.default_store


def plain(value: Any) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(data.encode("utf-8")).hexdigest()


# --- digests ------------------------------------------------------------------------------------


@pytest.mark.parametrize("value", ["Jean Dupont", 4, "FR76 3000", {"a": [1, 2]}, None])
def test_two_keys_give_two_digests_and_neither_is_plain_sha256(value: Any) -> None:
    first = Digester(TEST_KEY).digest("bridge-argument", value)
    second = Digester(OTHER_KEY).digest("bridge-argument", value)
    assert first != second
    assert plain(value) not in (first, second)
    for digest, key in ((first, TEST_KEY), (second, OTHER_KEY)):
        match = KEYED_DIGEST.fullmatch(digest)
        assert match is not None and match.group(1) == key.key_id


def test_the_plain_digester_is_the_former_sha256() -> None:
    assert PLAIN_SHA256.key_id is None
    assert PLAIN_SHA256.digest("bridge-argument", {"b": 1, "a": "é"}) == plain({"a": "é", "b": 1})


NONCE = bytes(range(100, 116))


def test_the_domains_are_separated() -> None:
    digester = Digester(TEST_KEY)
    digests = {digester.digest(domain, "42", nonce=NONCE) for domain in DOMAINS}  # type: ignore[arg-type]
    assert len(digests) == len(DOMAINS) == 5  # journal-seal (ADR-076), user-link (ADR-080)
    assert {
        "bridge-argument",
        "proposal-summary",
        "user-figure",
        "journal-seal",
        "user-link",
    } == DOMAINS
    one = digester.digest("bridge-argument", "42")
    assert digester.matches("bridge-argument", "42", one)
    assert not digester.matches("user-figure", "42", one)  # a call argument proves no figure
    link = "https://emplois.fictive.example/1"
    given = digester.digest("user-link", link)
    assert digester.matches("user-link", link, given)
    for other in DOMAINS - {"user-link"}:  # a link of the user proves nothing else, and back
        assert not digester.matches(other, link, given)  # type: ignore[arg-type]
        assert not digester.matches("user-link", link, digester.digest(other, link))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="domaine"):
        digester.digest("autre", "42")  # type: ignore[arg-type]


def test_the_digest_follows_the_documented_construction() -> None:
    """ADR-077: what the user recomputes by hand, with the key and the entry's nonce."""
    import hmac

    expected = hmac.new(
        bytes(range(32)),
        b"cerveau/proposal-summary/v2\x00" + NONCE + b'"acheter"',
        hashlib.sha256,
    ).hexdigest()
    digest = Digester(TEST_KEY).digest("proposal-summary", "acheter", nonce=NONCE)
    assert digest == f"hmac-sha256:{TEST_KEY.key_id}:{NONCE.hex()}:{expected}"
    with pytest.raises(ValueError, match="nonce"):
        Digester(TEST_KEY).digest("proposal-summary", "acheter", nonce=bytes(8))


def test_two_entries_of_the_same_value_have_different_digests() -> None:
    """The bridge is no oracle: a digest Claude Code obtains never equals a past entry's."""
    digester = Digester(TEST_KEY)
    first, second = (digester.digest("bridge-argument", "FR76 3000") for _ in range(2))
    assert first != second
    nonces = {KEYED_DIGEST.fullmatch(d).group(2) for d in (first, second)}  # type: ignore[union-attr]
    assert len(nonces) == 2


def test_the_user_checks_a_candidate_against_one_entry() -> None:
    digester = Digester(TEST_KEY)
    entry = digester.digest("bridge-argument", "FR76 3000")
    assert digester.matches("bridge-argument", "FR76 3000", entry)
    assert not digester.matches("bridge-argument", "FR76 3001", entry)
    assert not Digester(OTHER_KEY).matches("bridge-argument", "FR76 3000", entry)  # another key
    assert not digester.matches("bridge-argument", "FR76 3000", entry[:-1] + "0" * 1 + "x")
    assert not digester.matches("bridge-argument", "FR76 3000", plain("FR76 3000"))
    assert PLAIN_SHA256.matches("bridge-argument", "FR76 3000", plain("FR76 3000"))
    assert not PLAIN_SHA256.matches("bridge-argument", "FR76 3001", plain("FR76 3000"))


def test_the_key_id_is_stable_16_hex_and_not_the_key() -> None:
    again = AuditKey(bytes(range(32)))
    assert TEST_KEY.key_id == again.key_id != OTHER_KEY.key_id
    assert len(TEST_KEY.key_id) == 16 and int(TEST_KEY.key_id, 16) >= 0
    assert TEST_KEY.key_id not in bytes(range(32)).hex()
    shown = repr(TEST_KEY) + str(TEST_KEY) + repr(Digester(TEST_KEY))
    assert bytes(range(32)).hex() not in shown and TEST_KEY.to_text().strip() not in shown


@pytest.mark.parametrize("raw", [b"", bytes(31), bytes(33), "x" * 32])
def test_a_short_or_malformed_key_is_refused(raw: Any) -> None:
    with pytest.raises(AuditKeyError, match="32 octets"):
        AuditKey(raw)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "cerveau-audit-key:v1:",
        "cerveau-audit-key:v2:" + "A" * 43,
        "cerveau-audit-key:v1:" + "A" * 42,
        "cerveau-audit-key:v1:" + "A" * 44,
        "cerveau-audit-key:v1:" + "A" * 42 + "=",
        "cerveau-audit-key:v1:" + "A" * 42 + "B",  # non-canonical: unused bits set
        "cerveau-audit-key:v1:" + "A" * 42 + "+",
        "cerveau-audit-key:v1:" + "A" * 43 + "\n\n",
    ],
)
def test_a_malformed_key_file_is_refused(text: str) -> None:
    with pytest.raises(AuditKeyError):
        AuditKey.from_text(text)


def test_the_file_form_round_trips() -> None:
    text = TEST_KEY.to_text()
    assert text.startswith("cerveau-audit-key:v1:") and len(text.strip()) == 21 + 43
    assert AuditKey.from_text(text).key_id == TEST_KEY.key_id
    assert AuditKey.generate().key_id != AuditKey.generate().key_id


# --- the file store -----------------------------------------------------------------------------


def key_file(tmp_path: Path) -> FileKeyStore:
    return FileKeyStore(tmp_path / "config" / "cerveau" / "audit.key")


@POSIX
def test_a_0600_file_in_a_0700_folder_round_trips(tmp_path: Path) -> None:
    store = key_file(tmp_path)
    assert not store.exists()
    store.save(TEST_KEY)
    assert store.exists()
    assert os.stat(store.path).st_mode & 0o777 == 0o600
    assert os.stat(store.path.parent).st_mode & 0o777 == 0o700
    assert store.load().key_id == TEST_KEY.key_id
    store.save(OTHER_KEY)  # D3: the former key is replaced, not archived
    assert store.load().key_id == OTHER_KEY.key_id
    assert sorted(p.name for p in store.path.parent.iterdir()) == ["audit.key"]


@POSIX
@pytest.mark.parametrize("mode", [0o640, 0o604, 0o644, 0o660, 0o601])
def test_a_key_file_open_to_group_or_other_is_refused(tmp_path: Path, mode: int) -> None:
    store = key_file(tmp_path)
    store.save(TEST_KEY)
    os.chmod(store.path, mode)
    with pytest.raises(AuditKeyError, match="chmod 600"):
        store.load()


@POSIX
@pytest.mark.parametrize("mode", [0o750, 0o705, 0o755])
def test_a_key_folder_open_to_group_or_other_is_refused(tmp_path: Path, mode: int) -> None:
    store = key_file(tmp_path)
    store.save(TEST_KEY)
    os.chmod(store.path.parent, mode)
    with pytest.raises(AuditKeyError, match="chmod 700"):
        store.load()


@POSIX
def test_a_linked_key_file_is_refused(tmp_path: Path) -> None:
    elsewhere = key_file(tmp_path / "ailleurs")
    elsewhere.save(TEST_KEY)
    store = key_file(tmp_path)
    store.path.parent.mkdir(mode=0o700, parents=True)
    store.path.symlink_to(elsewhere.path)
    with pytest.raises(AuditKeyError):
        store.load()


@POSIX
def test_a_fifo_in_place_of_the_key_is_refused_without_blocking(tmp_path: Path) -> None:
    """O_NONBLOCK: a FIFO with no writer would otherwise hang the bridge's start."""
    store = key_file(tmp_path)
    store.path.parent.mkdir(mode=0o700, parents=True)
    os.mkfifo(store.path, 0o600)
    with pytest.raises(AuditKeyError, match="pas un fichier"):
        store.load()


@POSIX
def test_a_key_file_with_a_second_name_is_refused(tmp_path: Path) -> None:
    """A hard link elsewhere would let the key be read under another, unprotected name."""
    store = key_file(tmp_path)
    store.save(TEST_KEY)
    os.link(store.path, tmp_path / "copie")
    with pytest.raises(AuditKeyError, match="autre nom"):
        store.load()


@POSIX
def test_a_key_file_that_is_not_ascii_is_malformed(tmp_path: Path) -> None:
    store = key_file(tmp_path)
    store.save(TEST_KEY)
    store.path.write_bytes("clé\n".encode())
    with pytest.raises(AuditKeyError, match="mal formé"):
        store.load()


@POSIX
def test_a_key_folder_that_is_a_file_is_refused(tmp_path: Path) -> None:
    (tmp_path / "cerveau").write_text("x", encoding="utf-8")
    store = FileKeyStore(tmp_path / "cerveau" / "audit.key")
    with pytest.raises(AuditKeyError, match="pas un dossier"):
        store.load()


@POSIX
def test_saving_syncs_the_folder_and_leaves_no_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import stat

    synced: list[bool] = []
    real_fsync = os.fsync

    def fsync(fd: int) -> None:
        synced.append(stat.S_ISDIR(os.fstat(fd).st_mode))
        real_fsync(fd)

    monkeypatch.setattr(posixfile.os, "fsync", fsync)
    store = key_file(tmp_path)
    store.save(TEST_KEY)
    assert synced == [False, True]  # the file, then its folder after the move

    def broken(src: object, dst: object) -> None:
        raise OSError("disque plein")

    monkeypatch.setattr(posixfile.os, "replace", broken)
    with pytest.raises(OSError, match="disque plein"):
        store.save(OTHER_KEY)
    assert sorted(p.name for p in store.path.parent.iterdir()) == ["audit.key"]
    assert store.load().key_id == TEST_KEY.key_id


@POSIX
def test_an_account_without_a_home_is_an_audit_key_error(monkeypatch: pytest.MonkeyPatch) -> None:
    import pwd

    def missing(uid: int) -> object:
        raise KeyError(uid)

    monkeypatch.setattr(pwd, "getpwuid", missing)
    with pytest.raises(AuditKeyError, match="base des comptes"):
        posixfile.default_key_path()


def test_the_platform_store_is_built_without_reading_anything(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real lookup (conftest replaces it), each branch on every OS: one backend per platform,
    the other one never imported. Only built here, never loaded."""
    with monkeypatch.context() as windows_host:
        windows_host.setattr(keyed.sys, "platform", "win32")
        windows_host.setitem(sys.modules, "core.keystore.posixfile", None)  # unimportable
        windows = REAL_DEFAULT_STORE()
    assert isinstance(windows, CredentialStore) and windows.target == "CERVEAU/audit-key"
    elsewhere = tmp_path / "home" / ".config" / "cerveau" / "audit.key"
    monkeypatch.setattr(keyed.sys, "platform", "linux")
    monkeypatch.setattr(posixfile, "default_key_path", lambda: elsewhere)  # no account database
    posix = REAL_DEFAULT_STORE()
    assert isinstance(posix, FileKeyStore) and posix.path == elsewhere
    assert not posix.exists()


@POSIX
def test_the_posix_store_is_the_key_file_of_the_account() -> None:
    posix = REAL_DEFAULT_STORE()
    assert isinstance(posix, FileKeyStore) and posix.path == posixfile.default_key_path()


def test_the_digest_module_holds_no_platform_backend() -> None:
    """One backend per platform (ADR-077): the key file, the account database and the uids live in
    ``core.keystore.posixfile``, so that this module is fully covered on Windows too."""
    for name in ("FileKeyStore", "account_home", "default_key_path", "_too_open", "_OPEN_FLAGS"):
        assert not hasattr(keyed, name), name
    source = Path(keyed.__file__).read_text(encoding="utf-8")
    assert "getuid" not in source and "import pwd" not in source


def test_an_unreadable_journal_refuses_the_enrolment_check(tmp_path: Path) -> None:
    journal = AuditJournal(tmp_path / "journal.jsonl")
    journal.path.write_text("pas du json\n", encoding="utf-8")
    with pytest.raises(AuditKeyError, match="illisible"):
        keyed.enrolled_key_id(journal)


@POSIX
def test_a_missing_key_file_says_how_to_enroll(tmp_path: Path) -> None:
    store = key_file(tmp_path)
    store.path.parent.mkdir(mode=0o700, parents=True)
    with pytest.raises(AuditKeyError, match="absente"):
        store.load()


@POSIX
def test_no_environment_variable_moves_the_key_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """D1: a key path Claude Code could choose would be a key it knows."""
    before = posixfile.default_key_path()
    monkeypatch.setenv("HOME", "/tmp/ailleurs")
    monkeypatch.setenv("XDG_CONFIG_HOME", "/tmp/ailleurs/config")
    after = posixfile.default_key_path()
    assert after == before
    assert after.parts[-3:] == (".config", "cerveau", "audit.key")


def test_no_test_reads_a_real_key() -> None:
    """conftest: the store lookup refuses, whatever the machine holds."""
    with pytest.raises(AuditKeyError, match="tests"):
        load_audit_key()
    with pytest.raises(AuditKeyError, match="tests"):
        keyed.default_store()


# --- the Credential Manager, through a fake advapi32 --------------------------------------------


class FakeVault:
    """advapi32 as ctypes calls it: the blob travels through real CREDENTIALW structures."""

    def __init__(self) -> None:
        self.blobs: dict[str, bytes] = {}
        self.persist: dict[str, int] = {}
        self.error = 0
        self.alive: list[Any] = []
        self.freed = 0

    def read(self, target: str, kind: int, flags: int, out: Any) -> int:
        assert (kind, flags) == (wincred.CRED_TYPE_GENERIC, 0)
        if target not in self.blobs:
            self.error = wincred.ERROR_NOT_FOUND
            return 0
        blob = self.blobs[target]
        buffer = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
        credential = wincred.CREDENTIALW()
        credential.Type = kind
        credential.TargetName = target
        credential.CredentialBlobSize = len(blob)
        credential.CredentialBlob = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte))
        self.alive += [buffer, credential]
        out[0] = ctypes.pointer(credential)
        return 1

    def write(self, pointer: Any, flags: int) -> int:
        credential = pointer.contents
        assert credential.Type == wincred.CRED_TYPE_GENERIC and flags == 0
        size = credential.CredentialBlobSize
        self.blobs[credential.TargetName] = ctypes.string_at(credential.CredentialBlob, size)
        self.persist[credential.TargetName] = credential.Persist
        return 1

    def delete(self, target: str, kind: int, flags: int) -> int:
        if self.blobs.pop(target, None) is None:
            self.error = wincred.ERROR_NOT_FOUND
            return 0
        return 1

    def free(self, pointer: Any) -> None:
        self.freed += 1

    def api(self) -> wincred.CredApi:
        return wincred.CredApi(self.read, self.write, self.delete, self.free, lambda: self.error)


def test_a_fake_credential_manager_round_trips() -> None:
    vault = FakeVault()
    api = vault.api()
    assert wincred.read_generic("CERVEAU/test", api=api) is None
    wincred.write_generic("CERVEAU/test", bytes(range(32)), user="cerveau", api=api)
    assert vault.persist["CERVEAU/test"] == wincred.CRED_PERSIST_LOCAL_MACHINE == 2
    assert wincred.read_generic("CERVEAU/test", api=api) == bytes(range(32))
    assert vault.freed == 1  # CredFree after each successful read
    assert wincred.delete_generic("CERVEAU/test", api=api) is True
    assert wincred.delete_generic("CERVEAU/test", api=api) is False
    store = CredentialStore(api=api)
    assert store.target == "CERVEAU/audit-key" and not store.exists()
    with pytest.raises(AuditKeyError, match="absente"):
        store.load()
    store.save(TEST_KEY)
    assert vault.blobs["CERVEAU/audit-key"] == bytes(range(32))  # the raw 32 bytes
    assert store.load().key_id == TEST_KEY.key_id
    store.save(OTHER_KEY)  # D3: replaced
    assert store.load().key_id == OTHER_KEY.key_id


def test_a_credential_manager_error_is_an_audit_key_error() -> None:
    vault = FakeVault()
    vault.blobs["CERVEAU/audit-key"] = bytes(16)
    with pytest.raises(AuditKeyError, match="32 octets"):
        CredentialStore(api=vault.api()).load()
    failing = wincred.CredApi(lambda *a: 0, lambda *a: 0, lambda *a: 0, lambda p: None, lambda: 5)
    with pytest.raises(AuditKeyError, match="Win32 5"):
        CredentialStore(api=failing).load()
    with pytest.raises(AuditKeyError, match="Win32 5"):
        CredentialStore(api=failing).save(TEST_KEY)
    with pytest.raises(wincred.CredentialError, match="Win32 5"):
        wincred.delete_generic("CERVEAU/x", api=failing)


def test_an_oversized_credential_is_refused_both_ways() -> None:
    vault = FakeVault()
    api = vault.api()
    with pytest.raises(wincred.CredentialError, match="trop long"):
        wincred.write_generic("CERVEAU/x", bytes(2561), user="u", api=api)
    vault.blobs["CERVEAU/x"] = bytes(2561)
    with pytest.raises(wincred.CredentialError, match="trop long"):
        wincred.read_generic("CERVEAU/x", api=api)
    assert vault.freed == 1  # freed even when refused
    vault.blobs["CERVEAU/vide"] = b""
    assert wincred.read_generic("CERVEAU/vide", api=api) == b""


@pytest.mark.skipif(sys.platform == "win32", reason="hors Windows seulement")
def test_the_real_credential_manager_is_windows_only() -> None:
    with pytest.raises(wincred.CredentialError, match="Windows"):
        wincred.advapi32()


@pytest.mark.skipif(sys.platform != "win32", reason="Gestionnaire d'identification : Windows")
def test_the_real_credential_manager_round_trips_on_a_throwaway_target() -> None:
    """A_VERIFIER on the user's PC (ADR-077): the signatures of ``core.keystore.wincred``."""
    target = f"CERVEAU/test-{uuid.uuid4().hex}"
    try:
        assert wincred.read_generic(target) is None
        store = CredentialStore(target=target)
        store.save(TEST_KEY)
        assert store.load().key_id == TEST_KEY.key_id
        store.save(OTHER_KEY)
        assert store.load().key_id == OTHER_KEY.key_id
    finally:
        wincred.delete_generic(target)
    assert wincred.read_generic(target) is None


# --- enrolment and the bridge's digester --------------------------------------------------------


class MemoryStore:
    def __init__(self, key: AuditKey | None) -> None:
        self.key = key

    def exists(self) -> bool:
        return self.key is not None

    def load(self) -> AuditKey:
        if self.key is None:
            raise AuditKeyError("clé d'empreinte absente")
        return self.key

    def save(self, key: AuditKey) -> None:
        self.key = key


def test_the_bridge_digester_needs_the_key_enrolled_last(tmp_path: Path) -> None:
    journal = AuditJournal(tmp_path / "journal.jsonl")
    with pytest.raises(AuditKeyError, match="absente"):
        bridge_digester(journal, MemoryStore(None))
    with pytest.raises(AuditKeyError, match="aucun enrôlement"):
        bridge_digester(journal, MemoryStore(TEST_KEY))
    record_enrolment(journal, TEST_KEY, rotated=False)
    assert bridge_digester(journal, MemoryStore(TEST_KEY)).key_id == TEST_KEY.key_id
    record_enrolment(journal, OTHER_KEY, rotated=True)
    with pytest.raises(AuditKeyError, match="différente"):
        bridge_digester(journal, MemoryStore(TEST_KEY))
    assert bridge_digester(journal, MemoryStore(OTHER_KEY)).key_id == OTHER_KEY.key_id
    text = journal.path.read_text(encoding="utf-8") + "".join(
        p.read_text(encoding="utf-8") for p in journal.payload_dir.iterdir()
    )
    for key in (TEST_KEY, OTHER_KEY):
        assert key.raw().hex() not in text and key.to_text().strip() not in text
    assert verify(journal.path).ok


def test_the_module_imports_under_isolated_mode_without_site() -> None:
    """Like ``chain``: stdlib only, so that the hooks' Python can load it."""
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); "
        "import core.audit.keyed, core.keystore.wincred, core.keystore.posixfile; "
        "print(core.audit.keyed.PLAIN_SHA256.digest('bridge-argument', 1))"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-c", code, str(ROOT)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == plain(1)

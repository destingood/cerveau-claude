"""`cerveau audit enroll [--rotate]` (B362, ADR-077): the user's key, never shown, never ours.

The store lookup is replaced by a store under tmp_path (or a fake Credential Manager): no test
reads or writes the user's key (conftest).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from core.audit import AuditError, AuditJournal, keyed, verify
from core.audit.keyed import AuditKey, AuditKeyError, CredentialStore, FileKeyStore
from interfaces.cli.main import app as cli
from interfaces.mcp_server.server import Bridge
from tests.test_audit_keyed import FakeVault

runner = CliRunner()


@pytest.fixture
def journal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AuditJournal:
    path = tmp_path / "audit" / "journal.jsonl"
    monkeypatch.setenv("CERVEAU_AUDIT_JOURNAL", str(path))
    return AuditJournal(path)


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FileKeyStore:
    held = FileKeyStore(tmp_path / "home" / ".config" / "cerveau" / "audit.key")
    monkeypatch.setattr(keyed, "default_store", lambda: held)
    return held


@pytest.fixture
def terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("interfaces.cli.audit_key.interactive_terminal", lambda: True)


def enrolments(journal: AuditJournal) -> list[Any]:
    return journal.payloads(actor="owner", event="CONFIG_CHANGE", request_prefix="audit-key-")


def everything(journal: AuditJournal) -> str:
    return journal.path.read_text(encoding="utf-8") + "".join(
        p.read_text(encoding="utf-8") for p in sorted(journal.payload_dir.iterdir())
    )


def shows_no_key(text: str, key: AuditKey) -> bool:
    secret = key.to_text().strip()
    return secret not in text and secret.split(":")[-1] not in text and key.raw().hex() not in text


def test_enrolling_is_refused_without_a_terminal(
    journal: AuditJournal, store: FileKeyStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("interfaces.cli.audit_key.interactive_terminal", lambda: False)
    refused = runner.invoke(cli, ["audit", "enroll"])
    assert refused.exit_code == 2
    assert "terminal interactif" in refused.output
    assert not store.exists() and not journal.path.exists()


@pytest.mark.usefixtures("terminal")
def test_enrolling_stores_32_bytes_and_shows_only_the_key_id(
    journal: AuditJournal, store: FileKeyStore
) -> None:
    result = runner.invoke(cli, ["audit", "enroll"])
    assert result.exit_code == 0, result.output
    key = store.load()
    assert len(key.raw()) == 32
    assert key.key_id in result.output and "jamais affichée" in result.output
    assert shows_no_key(result.output, key)
    assert enrolments(journal) == [{"audit_key": "enrolled", "key_id": key.key_id}]
    assert shows_no_key(everything(journal), key)
    assert verify(journal.path).ok


@pytest.mark.usefixtures("terminal")
def test_an_existing_key_is_replaced_only_with_rotate(
    journal: AuditJournal, store: FileKeyStore
) -> None:
    assert runner.invoke(cli, ["audit", "enroll"]).exit_code == 0
    first = store.load()
    again = runner.invoke(cli, ["audit", "enroll"])
    assert again.exit_code == 1 and "--rotate" in again.output
    assert store.load().key_id == first.key_id
    rotated = runner.invoke(cli, ["audit", "enroll", "--rotate"])
    assert rotated.exit_code == 0, rotated.output
    second = store.load()
    assert second.key_id != first.key_id and "remplacée" in rotated.output
    assert sorted(p.name for p in store.path.parent.iterdir()) == ["audit.key"]  # no archive
    assert [p["audit_key"] for p in enrolments(journal)] == ["enrolled", "rotated"]
    assert [p["key_id"] for p in enrolments(journal)] == [first.key_id, second.key_id]
    for key in (first, second):
        assert shows_no_key(rotated.output + everything(journal), key)


@pytest.mark.usefixtures("terminal")
def test_the_bridge_refuses_a_key_that_is_not_the_latest_enrolled(
    journal: AuditJournal, store: FileKeyStore
) -> None:
    with pytest.raises(AuditKeyError, match="absente"):
        Bridge(journal=journal)
    assert runner.invoke(cli, ["audit", "enroll"]).exit_code == 0
    assert Bridge(journal=journal).keyed.key_id == store.load().key_id
    store.save(AuditKey(bytes(range(32))))  # a key put there by someone else than `enroll`
    with pytest.raises(AuditKeyError, match="différente de la dernière enrôlée"):
        Bridge(journal=journal)


@pytest.mark.usefixtures("terminal")
def test_a_rejected_store_is_reported_without_a_journal_entry(
    journal: AuditJournal, store: FileKeyStore
) -> None:
    store.save(AuditKey(bytes(range(32))))
    store.path.parent.chmod(0o755)
    result = runner.invoke(cli, ["audit", "enroll", "--rotate"])
    assert result.exit_code == 1 and "chmod 700" in result.output
    assert not journal.path.exists()


@pytest.mark.usefixtures("terminal")
def test_on_windows_the_key_goes_to_the_credential_manager(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch
) -> None:
    vault = FakeVault()
    monkeypatch.setattr(keyed, "default_store", lambda: CredentialStore(api=vault.api()))
    result = runner.invoke(cli, ["audit", "enroll"])
    assert result.exit_code == 0, result.output
    blob = vault.blobs["CERVEAU/audit-key"]
    assert len(blob) == 32 and vault.persist["CERVEAU/audit-key"] == 2
    key = AuditKey(blob)
    assert enrolments(journal) == [{"audit_key": "enrolled", "key_id": key.key_id}]
    assert shows_no_key(result.output + json.dumps(enrolments(journal)), key)


@pytest.mark.usefixtures("terminal")
def test_a_journal_that_refuses_the_enrolment_is_said(
    journal: AuditJournal, store: FileKeyStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The key is stored but not journaled: the bridge will refuse it, and the user is told."""

    def refuse(*args: object, **kwargs: object) -> None:
        raise AuditError("journal illisible")

    monkeypatch.setattr(keyed, "record_enrolment", refuse)
    result = runner.invoke(cli, ["audit", "enroll"])
    assert result.exit_code == 1 and "le pont la refusera" in result.output
    key = store.load()
    assert key.key_id in result.output and shows_no_key(result.output, key)
    with pytest.raises(AuditKeyError, match="aucun enrôlement"):
        Bridge(journal=journal)


@pytest.mark.usefixtures("terminal")
def test_the_enrolment_check_reads_the_journal_the_bridge_writes(
    journal: AuditJournal, store: FileKeyStore
) -> None:
    """CERVEAU_AUDIT_JOURNAL moves the enrolment and the bridge's journal together (ADR-077)."""
    assert runner.invoke(cli, ["audit", "enroll"]).exit_code == 0
    session = Bridge()  # its journal: default_journal_path, as for the enrolment
    assert session.log.path == journal.path
    assert session.keyed.key_id == store.load().key_id

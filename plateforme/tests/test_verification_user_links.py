"""An offres link proved by the user's own message (ADR-080, review of PR2, ``user_links.py``).

The hook's handshake names the address by a keyed ``bridge-argument`` digest; the user's message
holds it as a keyed ``user-link`` digest; the bridge reads the address only when both hold, in
one session, each handshake once. No test reads a real key (conftest)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.audit import AuditJournal
from core.audit.keyed import AuditKey, Digester
from core.verification import user_links as ul
from core.verification import user_said as us

KEY = Digester(AuditKey(bytes(range(32))))  # a test key (B362, conftest)
OTHER = Digester(AuditKey(bytes(range(1, 33))))
SESSION = "3f0c9d8e-1111-4a2b-9c3d-000000000001"
ELSEWHERE = "3f0c9d8e-2222-4a2b-9c3d-000000000002"
LINK = "https://emplois.fictive.example/offres/42"


@pytest.fixture
def journal(tmp_path: Path) -> AuditJournal:
    return AuditJournal(tmp_path / "audit" / "journal.jsonl")


def ask(journal: AuditJournal, url: str = LINK, session: str = SESSION) -> str:
    """What guard_bridge journals before an offres link call reaches the bridge."""
    return ul.record_link_request(journal, KEY, session, "prompt-1", "toolu_1", url)


def test_a_handshake_names_the_address_by_its_digest_only(journal: AuditJournal) -> None:
    for other in ("HTTPS://Emplois.Fictive.example:443/offres/42", f"{LINK} ", f" {LINK}"):
        with pytest.raises(ValueError, match="forme normale"):  # second review: exact form only
            ask(journal, other)
    handshake = ask(journal, LINK)
    [line] = journal.path.read_text(encoding="utf-8").splitlines()
    entry = json.loads(line)
    assert entry["request_id"].startswith(f"{ul.LINK_REQUEST_PREFIX}{SESSION}:")
    payload = journal.read_payload(entry["payload_ref"])
    assert payload["type"] == ul.REQUESTED and payload["id"] == handshake
    assert us.sealed(KEY, payload)
    assert KEY.matches("bridge-argument", {"lien": LINK}, payload["lien"])  # normal form
    assert "fictive" not in json.dumps(payload) and payload["tool_use_id"] == "toolu_1"
    found = ul.find_link_handshake(journal, KEY, LINK)
    assert found is not None and (found.id, found.session_id) == (handshake, SESSION)


@pytest.mark.parametrize(
    ("url", "prompt_id", "session"),
    [
        ("ftp://emplois.fictive.example/1", "p", SESSION),  # no normal form
        (LINK, None, SESSION),  # no prompt
        (LINK, "p", "pas une session !"),
    ],
)
def test_a_handshake_needs_an_address_a_prompt_and_a_session(
    journal: AuditJournal, url: str, prompt_id: str | None, session: str
) -> None:
    with pytest.raises(ValueError):
        ul.record_link_request(journal, KEY, session, prompt_id, None, url)


def test_a_link_is_given_only_by_a_sealed_message_of_the_session(journal: AuditJournal) -> None:
    assert not ul.user_gave(journal, SESSION, KEY, LINK)
    us.record_prompt(journal, KEY, ELSEWHERE, "p0", f"Lis {LINK}")  # another session's message
    assert not ul.user_gave(journal, SESSION, KEY, LINK)
    us.record_prompt(journal, KEY, SESSION, "p1", "Voici https://autre.fictive.example/7")
    assert not ul.user_gave(journal, SESSION, KEY, LINK)
    us.record_prompt(journal, KEY, SESSION, "p2", f"Lis cette offre : {LINK}.")
    assert ul.user_gave(journal, SESSION, KEY, LINK)
    assert not ul.user_gave(journal, SESSION, KEY, f"{LINK}?nom=Camille")  # a fact added
    assert not ul.user_gave(journal, SESSION, OTHER, LINK)  # another key proves nothing


def test_forged_and_malformed_messages_prove_nothing(journal: AuditJournal) -> None:
    """An argument's digest is no user-link one; an unsealed or malformed entry adds nothing."""
    prefix = f"{us.MESSAGE_PREFIX}{SESSION}:x"
    argument = KEY.digest("bridge-argument", LINK)
    as_figure = KEY.digest("user-figure", LINK)
    given = KEY.digest("user-link", LINK)
    for payload in [
        us.seal(KEY, {"type": "message_utilisateur", "session_id": SESSION, "liens": [argument]}),
        us.seal(KEY, {"type": "message_utilisateur", "session_id": SESSION, "liens": [as_figure]}),
        us.seal(KEY, {"type": "message_utilisateur", "session_id": SESSION, "liens": given}),
        us.seal(KEY, {"type": "message_utilisateur", "session_id": SESSION, "liens": [3]}),
        us.seal(KEY, {"type": "message_utilisateur", "session_id": ELSEWHERE, "liens": [given]}),
        us.seal(KEY, {"type": "autre", "session_id": SESSION, "liens": [given]}),
        {"type": "message_utilisateur", "session_id": SESSION, "liens": [given]},  # unsealed
    ]:
        journal.append(actor="interface", event="DECISION", request_id=prefix, payload=payload)
    assert not ul.user_gave(journal, SESSION, KEY, LINK)


def test_a_handshake_serves_once(journal: AuditJournal) -> None:
    ask(journal)
    found = ul.find_link_handshake(journal, KEY, LINK, session=SESSION)
    assert found is not None
    ul.record_link_check(journal, KEY, found, given=True, source="test")
    consumed = ul.consumed_link_handshakes(journal, SESSION)
    assert consumed == {found.id} == ul.consumed_link_handshakes(journal)
    assert ul.find_link_handshake(journal, KEY, LINK, consumed, session=SESSION) is None
    [check] = [
        journal.read_payload(json.loads(line)["payload_ref"])
        for line in journal.path.read_text(encoding="utf-8").splitlines()
        if f'"{ul.LINK_CHECK_PREFIX}' in line
    ]
    assert check["donne_par_l_utilisateur"] is True and us.sealed(KEY, check)
    assert "fictive" not in json.dumps(check)


def test_a_handshake_is_of_its_address_and_its_session(journal: AuditJournal) -> None:
    ask(journal, "https://autre.fictive.example/7")
    assert ul.find_link_handshake(journal, KEY, LINK) is None
    ask(journal, session=ELSEWHERE)
    assert ul.find_link_handshake(journal, KEY, LINK, session=SESSION) is None
    found = ul.find_link_handshake(journal, KEY, LINK, session=ELSEWHERE)
    assert found is not None and found.session_id == ELSEWHERE
    assert ul.find_link_handshake(journal, OTHER, LINK) is None  # sealed with another key


def test_an_unbound_bridge_refuses_a_link_two_sessions_asked(journal: AuditJournal) -> None:
    ask(journal)
    ask(journal)  # two of one session: the latest, no ambiguity
    found = ul.find_link_handshake(journal, KEY, LINK)
    assert found is not None and found.session_id == SESSION
    ask(journal, session=ELSEWHERE)
    with pytest.raises(us.AmbiguousHandshake):
        ul.find_link_handshake(journal, KEY, LINK)
    assert ul.find_link_handshake(journal, KEY, LINK, session=SESSION) is not None


def test_a_malformed_handshake_is_left_out(journal: AuditJournal) -> None:
    prefix = f"{ul.LINK_REQUEST_PREFIX}{SESSION}:x"
    digest = ul.link_digest(KEY, LINK)
    base = {"id": "h1", "session_id": SESSION, "prompt_id": "p", "tool_use_id": "t", "lien": digest}
    for payload in [
        us.seal(KEY, {**base, "type": "autre"}),
        us.seal(KEY, {**base, "type": ul.REQUESTED, "lien": 3}),
        us.seal(KEY, {**base, "type": ul.REQUESTED, "session_id": ELSEWHERE}),
        {**base, "type": ul.REQUESTED},  # unsealed
    ]:
        journal.append(actor="interface", event="DECISION", request_id=prefix, payload=payload)
    assert ul.find_link_handshake(journal, KEY, LINK, session=SESSION) is None

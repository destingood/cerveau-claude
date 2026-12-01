"""The user's own figures, journaled from their message (B360, ADR-076, ``user_said.py``).

A message goes to the journal by the keyed ``user-figure`` digests of its numbers and dates, a nonce
each, never by its text or a number in clear; the bridge finds a session's figures, and the session
of a ``verifier`` call through the hook's handshake. No test reads a real key (conftest).
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from core.audit import AuditJournal, verify
from core.audit.keyed import AuditKey, Digester
from core.verification import user_said as us
from core.verification.dates import extract_dates
from core.verification.numbers import NumberMention, Reading, extract_numbers

KEY = Digester(AuditKey(bytes(range(32))))  # a test key (B362, conftest)
OTHER = Digester(AuditKey(bytes(range(1, 33))))
SESSION = "3f0c9d8e-1111-4a2b-9c3d-000000000001"
ELSEWHERE = "3f0c9d8e-2222-4a2b-9c3d-000000000002"
MESSAGE = "J'ai 25 000 € sur mon Livret A depuis le 3 décembre 2024, et je perds 2 % par an."


@pytest.fixture
def journal(tmp_path: Path) -> AuditJournal:
    return AuditJournal(tmp_path / "audit" / "journal.jsonl")


def number(text: str) -> NumberMention:
    (mention,) = extract_numbers(text)
    return mention


def payloads(journal: AuditJournal) -> list[dict[str, Any]]:
    lines = journal.path.read_text(encoding="utf-8").splitlines()
    return [journal.read_payload(json.loads(line)["payload_ref"]) for line in lines]


def journal_text(journal: AuditJournal) -> str:
    texts = [journal.path.read_text(encoding="utf-8")]
    texts += [p.read_text(encoding="utf-8") for p in sorted(journal.payload_dir.iterdir())]
    return "\n".join(texts)


# --- keys ---------------------------------------------------------------------------------------


def test_the_answer_is_normalised_before_its_digest() -> None:
    assert us.normalise_answer("  Ton  solde :\n\t25 € ") == "Ton solde : 25 €"
    assert us.normalise_answer("été") == "été"  # NFC


@pytest.mark.parametrize(
    ("said", "draft"),
    [
        ("25 000 €", "25000 euros"),
        ("vingt-cinq mille euros", "25 000 €"),
        ("3 millions €", "trois millions d'euros"),
        ("12 %", "douze pour cent"),
        ("deux virgule cinq pour cent", "2,5 %"),
    ],
)
def test_two_writings_of_one_figure_share_a_key(said: str, draft: str) -> None:
    assert us.number_keys(number(said)) & us.number_keys(number(draft))


@pytest.mark.parametrize(
    ("said", "draft"),
    [
        ("25 k€", "25 000 €"),  # 25 k€ is a rounding, 25 000 € is not
        ("25 000 €", "25 000 $"),
        ("25 000 €", "25 000"),
        ("12 %", "0,12"),  # a percentage is not a fraction
        ("12 345 €", "12 300 €"),
        ("trois millions d'euros", "3 000 000 €"),  # a scale of a million rounds, as in digits
    ],
)
def test_other_writings_are_other_claims(said: str, draft: str) -> None:
    assert not us.number_keys(number(said)) & us.number_keys(number(draft))


def test_an_ambiguous_writing_gives_each_reading() -> None:
    assert us.number_keys(number("1,234 €")) == {"nombre:1.234:0.0005::EUR", "nombre:1234:0.5::EUR"}


def test_a_date_gives_the_keys_of_all_its_readings() -> None:
    (day,) = extract_dates("le 3 décembre 2024")
    assert us.said_keys(day) == {"date:2024-12-03"}
    (clock,) = extract_dates("à 19 h")
    assert us.said_keys(clock) == {"heure:19,0", "heure_paris:19,0"}
    (span,) = extract_dates("pendant 2 h")
    assert us.said_keys(span) == {"duree:120"}
    assert us.said_keys(number("2 %")) == {"nombre:2:0.5:%:"}


# --- what the user said -------------------------------------------------------------------------


def test_a_number_of_the_user_is_theirs_with_its_sign_and_never_as_a_metric() -> None:
    said = us.UserSaid.of_texts([MESSAGE])
    assert said.number(number("tes 25 000 €"))
    assert said.number(number("une perte de 2 %"))
    assert not said.number(number("une hausse de 2 %"))  # the contrary sign
    assert not said.number(number("ta VaR de 25 000 €"))  # never a metric
    assert not said.number(number("tes 26 000 €"))
    empty = NumberMention("x", 0, 1, (Reading(Decimal("0.12"), Decimal("0.005"), True),))
    assert not said.number(empty)  # no key: nothing to match


def test_a_date_of_the_user_needs_every_key_of_a_reading() -> None:
    said = us.UserSaid.of_texts([MESSAGE])
    (day,) = extract_dates("le 3 décembre 2024")
    (other,) = extract_dates("le 4 décembre 2024")
    assert said.date(day.keys)
    assert not said.date(other.keys)
    assert not said.date(frozenset())
    assert not us.NOTHING_SAID.date(day.keys)


def test_figures_are_read_as_a_draft_is_read() -> None:
    assert us.has_figures("Le 3 décembre 2024.")
    assert us.has_figures("Il reste 3 options.")
    assert not us.has_figures("Trois options, étape 2, voir [1].")


# --- journal ------------------------------------------------------------------------------------


def test_a_message_is_journaled_by_keyed_digests_only(journal: AuditJournal) -> None:
    written = us.record_prompt(journal, KEY, SESSION, "prompt-1", MESSAGE)
    assert written["comptes"] == {"nombres": 2, "dates": 1, "empreintes": 3}
    assert [n["signe"] for n in written["nombres"]] == [None, "-"]
    assert written["tronque"] is False and written["digest_key_id"] == KEY.key_id
    [entry] = [json.loads(line) for line in journal.path.read_text(encoding="utf-8").splitlines()]
    assert entry["request_id"].startswith(f"{us.MESSAGE_PREFIX}{SESSION}:")
    assert (entry["actor"], entry["event"]) == ("interface", "DECISION")
    text = journal_text(journal)
    for clear in ("25 000", "25000", "Livret", "2024", "2 %", '"2"', "décembre"):
        assert clear not in text  # neither the text nor a number (R6)
    digests = [d for n in written["nombres"] for d in n["empreintes"]] + written["dates"]
    assert all(d.startswith(f"hmac-sha256:{KEY.key_id}:") for d in digests)
    assert len(set(digests)) == len(digests)
    assert verify(journal.path).ok


def test_the_same_figure_twice_has_two_digests(journal: AuditJournal) -> None:
    first = us.record_prompt(journal, KEY, SESSION, "p1", "25 000 €")
    second = us.record_prompt(journal, KEY, SESSION, "p2", "25 000 €")
    assert first["nombres"][0]["empreintes"] != second["nombres"][0]["empreintes"]  # nonces


def test_a_long_message_keeps_its_first_figures(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(us, "MAX_FIGURES", 2)
    written = us.record_prompt(journal, KEY, SESSION, "p", "1 €, 2 €, 3 € le 3 décembre 2024")
    assert len(written["nombres"]) == 2 and written["dates"] == []
    assert written["tronque"] is True and written["comptes"]["nombres"] == 3


@pytest.mark.parametrize("session", [None, 12, "", "a b", "x:y", "s" * 129])
def test_a_session_id_must_be_fit_for_a_prefix(journal: AuditJournal, session: object) -> None:
    with pytest.raises(ValueError, match="session"):
        us.record_prompt(journal, KEY, session, "p", MESSAGE)  # type: ignore[arg-type]
    assert not journal.path.exists()


def test_the_session_evidence_matches_with_the_key(journal: AuditJournal) -> None:
    us.record_prompt(journal, KEY, SESSION, "p1", MESSAGE)
    us.record_prompt(journal, KEY, ELSEWHERE, "p2", "J'ai 99 000 € et le 5 mai 2025.")
    said = us.session_evidence(journal, SESSION, KEY)
    assert said.number(number("tes 25 000 €"))
    assert not said.number(number("tes 99 000 €"))  # another session's message
    (day,) = extract_dates("le 3 décembre 2024")
    (other,) = extract_dates("le 5 mai 2025")
    assert said.date(day.keys) and not said.date(other.keys)
    assert not us.session_evidence(journal, SESSION, OTHER).number(number("25 000 €"))


def test_a_bridge_digest_is_never_a_user_figure(journal: AuditJournal) -> None:
    """Domains (B362): the digest the bridge takes of a chosen value proves nothing of the user."""
    key = next(iter(us.number_keys(number("25 000 €"))))
    argument = KEY.digest("bridge-argument", key)
    assert not KEY.matches(us.FIGURE_DOMAIN, key, argument)
    forged = us.UserSaid(
        (us.SaidNumber((argument,), None),), (), us.session_evidence(journal, SESSION, KEY).match
    )
    assert not forged.number(number("25 000 €"))


def test_malformed_entries_add_nothing(journal: AuditJournal) -> None:
    prefix = f"{us.MESSAGE_PREFIX}{SESSION}:x"
    good = us.record_prompt(journal, KEY, SESSION, "p", "25 000 €")["nombres"][0]["empreintes"]
    for payload in [
        None,
        ["liste"],
        {"type": "autre", "session_id": SESSION},
        {"type": "message_utilisateur", "session_id": ELSEWHERE, "nombres": [{"empreintes": good}]},
        {
            "type": "message_utilisateur",
            "session_id": SESSION,
            "nombres": [
                "x",
                {"empreintes": "x"},
                {"empreintes": [1]},
                {"empreintes": good, "signe": "?"},
            ],
            "dates": "x",
        },
    ]:
        journal.append(actor="interface", event="DECISION", request_id=prefix, payload=payload)
    said = us.session_evidence(journal, SESSION, KEY)
    assert len(said.numbers) == 1 and said.dates == ()


def test_the_bridge_use_and_the_answers_are_one_session_s(journal: AuditJournal) -> None:
    assert not us.bridge_used(journal, SESSION)
    assert us.last_answer(journal, SESSION) is None
    us.record_bridge_used(journal, SESSION, "toolu_1")
    us.record_answer(
        journal, SESSION, "p", decision="refus", reason="x", digest=None, key_id=None,
        continuing=False,
    )  # fmt: skip
    us.record_answer(
        journal, ELSEWHERE, "p", decision="permis", reason="x", digest=None, key_id=None,
        continuing=True,
    )  # fmt: skip
    assert us.bridge_used(journal, SESSION) and not us.bridge_used(journal, ELSEWHERE)
    assert (us.last_answer(journal, SESSION) or {})["decision"] == "refus"
    entries = [json.loads(line) for line in journal.path.read_text(encoding="utf-8").splitlines()]
    assert [e["actor"] for e in entries] == ["interface", "policy", "policy"]


def test_the_handshake_names_the_session_of_a_draft(journal: AuditJournal) -> None:
    draft = "Tes 25 000 € sur le Livret A."
    assert us.find_handshake(journal, KEY, draft) is None
    first = us.record_request(journal, KEY, SESSION, "p1", "toolu_1", draft)
    us.record_request(journal, KEY, ELSEWHERE, "p2", "toolu_2", "Autre brouillon, 3 €.")
    found = us.find_handshake(journal, KEY, "  Tes 25 000 €\nsur le Livret A. ")
    assert found is not None
    assert (found.id, found.session_id, found.prompt_id, found.tool_use_id) == (
        first, SESSION, "p1", "toolu_1",
    )  # fmt: skip
    assert us.find_handshake(journal, KEY, draft, consumed={first}) is None
    assert us.find_handshake(journal, OTHER, draft) is None
    assert us.find_handshake(journal, KEY, "Tes 25 001 € sur le Livret A.") is None
    assert "25 000" not in journal_text(journal)


def test_a_malformed_handshake_is_skipped(journal: AuditJournal) -> None:
    draft = "Tes 25 000 €."
    digest = us.draft_digest(KEY, draft)
    base = {"type": "verification_demandee", "id": "h", "session_id": SESSION, "prompt_id": "p"}
    for payload in [
        None,
        {**base, "type": "autre"},
        {**base, "tool_use_id": None, "brouillon": digest},
        {**base, "tool_use_id": "t", "session_id": "a b", "brouillon": digest},
    ]:
        journal.append(
            actor="interface", event="DECISION", request_id=us.REQUEST_PREFIX, payload=payload
        )
    assert us.find_handshake(journal, KEY, draft) is None


def test_a_verification_counts_for_its_prompt_and_its_exact_text(journal: AuditJournal) -> None:
    answer = "Tes 25 000 € sur le Livret A."
    digest = us.draft_digest(KEY, answer)
    rows = [
        {"prompt_id": "p0", "verification": {"ok": True}, "brouillon": digest},
        {"prompt_id": "p1", "verification": "ok", "brouillon": digest},
        {"prompt_id": "p1", "verification": {"ok": False}, "brouillon": digest},
        {"prompt_id": "p1", "verification": {"ok": True}, "brouillon": None},
    ]
    assert not us.verified(rows, KEY, "p1", answer)
    good = {"prompt_id": "p1", "verification": {"ok": True}, "brouillon": digest}
    assert us.verified([*rows, good], KEY, "p1", answer.replace(" ", "  "))
    assert not us.verified([*rows, good], KEY, "p1", "Tes 25 000 € sur le Livret B.")
    assert not us.verified([*rows, good], KEY, None, answer)
    assert us.verified([{**good, "prompt_id": ""}], KEY, None, answer)  # no prompt_id at all


def test_the_bridge_verifications_are_read_by_session(journal: AuditJournal) -> None:
    for session, handshake in ((SESSION, "h1"), (ELSEWHERE, "h2")):
        journal.append(
            actor="interface",
            event="DECISION",
            request_id=f"{us.VERIFIED_PREFIX}{session}:x",
            payload={"type": "verification", "session_id": session, "poignee": handshake},
        )
    journal.append(
        actor="interface",
        event="DECISION",
        request_id=f"{us.VERIFIED_PREFIX}{SESSION}:y",
        payload={"type": "verification", "session_id": SESSION},
    )
    assert [p["poignee"] for p in us.verifications(journal, ELSEWHERE)] == ["h2"]
    assert len(us.verifications(journal, SESSION)) == 2
    assert us.consumed_handshakes(journal) == {"h1", "h2"}


def test_a_date_value_is_written_plainly() -> None:
    assert us.date_keys([("date", date(2026, 12, 1)), ("jour", (12, 1)), ("duree", 90)]) == {
        "date:2026-12-01",
        "jour:12,1",
        "duree:90",
    }


def test_the_module_imports_under_isolated_mode_without_site() -> None:
    """The hooks import it with whatever Python runs them, without the project's packages."""
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); "
        "from core.verification import user_said; "
        "print(sorted(user_said.number_keys(user_said.extract_numbers('25 000 €')[0])))"
    )
    root = Path(us.__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-c", code, str(root)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "['nombre:25000:0.5::EUR']"

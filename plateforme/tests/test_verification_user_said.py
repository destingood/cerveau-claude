"""The user's own figures, journaled from their message (B360, ADR-076, ``user_said.py``).

A message goes to the journal by the keyed ``user-figure`` digests of its numbers and dates, a nonce
each, never by its text or a number in clear; the bridge finds a session's figures, and the session
of a ``verifier`` call through the hook's handshake. No test reads a real key (conftest).
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from core.audit import AuditJournal, verify
from core.audit.keyed import AuditKey, Digester, record_enrolment
from core.verification import user_said as us
from core.verification.dates import extract_dates
from core.verification.numbers import NumberMention, Reading, extract_numbers

TEST_KEY = AuditKey(bytes(range(32)))  # a test key (B362, conftest)
OTHER_KEY = AuditKey(bytes(range(1, 33)))
KEY = Digester(TEST_KEY)
OTHER = Digester(OTHER_KEY)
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


# Digests, hashes, nonces and the clock are random: a figure searched in clear may show up in them
# by chance (CI once found "25000" inside a prev_hash). They are left out of the clear-text checks.
_RANDOM = re.compile(r'[0-9a-f]{16,}|"ts":\s*"[^"]*"')


def without_random(text: str) -> str:
    return _RANDOM.sub("", text)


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
    numbers, dates = us.figures("Le 3 décembre 2024, il reste 3 options.")
    assert [m.text for m in numbers] == ["3"] and [d.text for d in dates] == ["3 décembre 2024"]


@pytest.mark.parametrize("prompt_id", [None, 3, "", "a b", "x" * 129, "é"])
def test_a_prompt_id_is_required(prompt_id: object) -> None:
    """Review of B360, finding 6: a missing prompt_id fails closed, never ``""``."""
    with pytest.raises(ValueError, match="prompt_id"):
        us.prompt_id_of(prompt_id)
    assert us.prompt_id_of("2b1f-9c") == "2b1f-9c"


# --- journal ------------------------------------------------------------------------------------


def test_a_message_is_journaled_by_keyed_digests_only(journal: AuditJournal) -> None:
    written = us.record_prompt(journal, KEY, SESSION, "prompt-1", MESSAGE)
    assert written["comptes"] == {"nombres": 2, "dates": 1, "empreintes": 3}
    assert [n["signe"] for n in written["nombres"]] == [None, "-"]
    assert written["tronque"] is False and written["digest_key_id"] == KEY.key_id
    [entry] = [json.loads(line) for line in journal.path.read_text(encoding="utf-8").splitlines()]
    assert entry["request_id"].startswith(f"{us.MESSAGE_PREFIX}{SESSION}:")
    assert (entry["actor"], entry["event"]) == ("interface", "DECISION")
    text = without_random(journal_text(journal))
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


def test_a_message_s_addresses_are_journaled_by_user_link_digests_only(
    journal: AuditJournal,
) -> None:
    """ADR-080, review of PR2: offres reads only an address the user wrote; the journal keeps
    each in normal form, as a keyed ``user-link`` digest, never in clear (R6)."""
    message = "Lis https://Emplois.Fictive.example/offres/42 et https://autre.fictive.example/7."
    written = us.record_prompt(journal, KEY, SESSION, "p", message)
    first, second = written["liens"]
    assert KEY.matches("user-link", "https://emplois.fictive.example/offres/42", first)
    assert KEY.matches("user-link", "https://autre.fictive.example/7", second)
    assert not KEY.matches("user-figure", "https://autre.fictive.example/7", second)
    assert written["comptes"] == {"nombres": 0, "dates": 0, "empreintes": 0}  # figures only
    text = without_random(journal_text(journal)).casefold()
    for clear in ("fictive", "offres", "https", "emplois"):
        assert clear not in text
    assert us.record_prompt(journal, KEY, SESSION, "p2", MESSAGE)["liens"] == []


def test_malformed_entries_add_nothing(journal: AuditJournal) -> None:
    prefix = f"{us.MESSAGE_PREFIX}{SESSION}:x"
    good = us.record_prompt(journal, KEY, SESSION, "p", "25 000 €")["nombres"][0]["empreintes"]
    for payload in [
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
        stamped = us.seal(KEY, payload)
        journal.append(actor="interface", event="DECISION", request_id=prefix, payload=stamped)
    journal.append(actor="interface", event="DECISION", request_id=prefix, payload=["liste"])
    said = us.session_evidence(journal, SESSION, KEY)
    assert len(said.numbers) == 1 and said.dates == ()


def test_an_entry_forged_or_altered_without_the_key_counts_for_nothing(
    journal: AuditJournal,
) -> None:
    """Review of B360, finding 4: an entry copied, rewritten or written with another key."""
    good = us.record_prompt(journal, KEY, SESSION, "p", "25 000 €")
    stolen = {**good, "session_id": ELSEWHERE}  # another session's figures, seal copied
    journal.append(
        actor="interface",
        event="DECISION",
        request_id=f"{us.MESSAGE_PREFIX}{ELSEWHERE}:x",
        payload=stolen,
    )
    unsealed = {k: v for k, v in stolen.items() if k != us.SEAL}
    journal.append(
        actor="interface",
        event="DECISION",
        request_id=f"{us.MESSAGE_PREFIX}{ELSEWHERE}:y",
        payload=unsealed,
    )
    us.record_prompt(journal, OTHER, ELSEWHERE, "p", "25 000 €")
    assert not us.session_evidence(journal, ELSEWHERE, KEY).numbers
    assert us.session_evidence(journal, SESSION, KEY).numbers


def test_the_reader_checks_each_line_and_payload(journal: AuditJournal) -> None:
    """Review of B360, finding 4: a payload file or a journal line rewritten is left out."""
    us.record_prompt(journal, KEY, SESSION, "p1", "25 000 €")
    us.record_prompt(journal, KEY, SESSION, "p2", "26 000 €")
    us.record_prompt(journal, KEY, SESSION, "p3", "27 000 €")
    lines = journal.path.read_text(encoding="utf-8").splitlines()
    first, second, third = (json.loads(line) for line in lines)
    target = journal.payload_dir / (first["payload_ref"].removeprefix("sha256:") + ".json")
    target.write_text(target.read_text(encoding="utf-8").replace("p1", "p9"), encoding="utf-8")
    second["ts"] = "2000-01-01T00:00:00.000+00:00"  # rewritten: its hash no longer holds
    gone = journal.payload_dir / (third["payload_ref"].removeprefix("sha256:") + ".json")
    gone.unlink()
    journal.path.write_text(
        "\n".join([lines[0], json.dumps(second, separators=(",", ":")), lines[2]]) + "\n",
        encoding="utf-8",
    )
    prefix = f"{us.MESSAGE_PREFIX}{SESSION}:"
    assert us.entries(journal, prefix, actor="interface", event="DECISION") == []


def test_the_reader_parses_only_the_lines_of_its_prefix(journal: AuditJournal) -> None:
    us.record_prompt(journal, KEY, SESSION, "p1", "25 000 €")
    with journal.path.open("a", encoding="utf-8") as handle:
        handle.write("pas une entrée\n")
    prefix = f"{us.MESSAGE_PREFIX}{SESSION}:"
    assert len(us.entries(journal, prefix, actor="interface", event="DECISION")) == 1
    assert us.entries(journal, prefix, actor="policy", event="DECISION") == []
    with journal.path.open("a", encoding="utf-8") as handle:
        handle.write('{"request_id":"' + prefix + 'x", cassé}\n')
    with pytest.raises(us.AuditError, match="illisible"):
        us.entries(journal, prefix, actor="interface", event="DECISION")


def test_an_unreadable_journal_raises(journal: AuditJournal) -> None:
    journal.path.mkdir(parents=True)  # a folder: it cannot be read as a file
    with pytest.raises(us.AuditError, match="journal illisible"):
        us.entries(journal, us.MESSAGE_PREFIX, actor="interface", event="DECISION")


class HeldKey:
    """A key store that holds a test key."""

    def __init__(self, key: AuditKey) -> None:
        self.key = key

    def exists(self) -> bool:
        return True

    def load(self) -> AuditKey:
        return self.key

    def save(self, key: AuditKey) -> None:  # pragma: no cover - never called
        raise AssertionError("no test writes a key")


def test_the_key_is_the_one_enrolled_last(journal: AuditJournal) -> None:
    store = HeldKey(TEST_KEY)
    with pytest.raises(us.AuditKeyError, match="aucun enrôlement"):
        us.journal_digester(journal, store)
    record_enrolment(journal, OTHER_KEY, rotated=False)
    with pytest.raises(us.AuditKeyError, match="différente"):
        us.journal_digester(journal, store)
    record_enrolment(journal, TEST_KEY, rotated=True)
    assert us.journal_digester(journal, store).key_id == KEY.key_id


def test_a_turn_that_is_no_prompt_is_journaled_by_its_type_only(journal: AuditJournal) -> None:
    us.record_skipped(journal, SESSION, "poll_event; J'ai 25 000 €")
    [payload] = payloads(journal)
    assert payload["type"] == "tour_non_utilisateur" and payload["session_id"] == SESSION
    assert payload["origine"] == "poll_event__J_ai_25_000__"
    assert not us.session_evidence(journal, SESSION, KEY).numbers


def test_the_answers_are_one_session_s(journal: AuditJournal) -> None:
    assert us.last_answer(journal, SESSION, KEY) is None
    us.record_answer(
        journal, None, SESSION, "p", decision="refus", reason="x", digest=None, continuing=False
    )
    assert (us.last_answer(journal, SESSION, None) or {})["decision"] == "refus"
    us.record_answer(
        journal, KEY, SESSION, "p", decision="permis", reason="x", digest=None, continuing=True
    )
    assert (us.last_answer(journal, SESSION, KEY) or {})["decision"] == "permis"
    assert (us.last_answer(journal, SESSION, None) or {})["decision"] == "refus"
    us.record_answer(
        journal, OTHER, SESSION, "p", decision="permis", reason="x", digest=None, continuing=True
    )
    assert (us.last_answer(journal, SESSION, KEY) or {})["decision"] == "permis"
    assert us.last_answer(journal, ELSEWHERE, KEY) is None
    entries = [json.loads(line) for line in journal.path.read_text(encoding="utf-8").splitlines()]
    assert {e["actor"] for e in entries} == {"policy"}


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
    with pytest.raises(ValueError, match="prompt_id"):
        us.record_request(journal, KEY, SESSION, None, "toolu_3", draft)


def test_a_bound_bridge_takes_its_session_s_handshakes_only(journal: AuditJournal) -> None:
    """Review of B360, finding 5: another session's handshake for the same draft is not taken."""
    draft = "Tes 12 345 € restent."
    us.record_request(journal, KEY, SESSION, "pA", "tA", draft)
    us.record_request(journal, KEY, ELSEWHERE, "pB", "tB", draft)
    found = us.find_handshake(journal, KEY, draft, session=SESSION)
    assert found is not None and found.session_id == SESSION
    assert us.find_handshake(journal, KEY, draft, session="sans-poignee") is None
    misfiled = us.seal(
        KEY,
        {
            "type": "verification_demandee",
            "id": "h9",
            "session_id": ELSEWHERE,
            "prompt_id": "p",
            "tool_use_id": "t",
            "brouillon": us.draft_digest(KEY, draft),
        },
    )  # filed under SESSION's prefix, but of another session
    journal.append(
        actor="interface",
        event="DECISION",
        request_id=f"{us.REQUEST_PREFIX}{SESSION}:x",
        payload=misfiled,
    )
    found = us.find_handshake(journal, KEY, draft, session=SESSION)
    assert found is not None and (found.session_id, found.id) != (ELSEWHERE, "h9")


def test_review2_an_unbound_bridge_refuses_a_draft_two_sessions_asked_for(
    journal: AuditJournal,
) -> None:
    """Second review, rest of finding 10: on its first verification, the bridge took the latest
    unused handshake of any session (the review's probe ``test_f10``)."""
    draft = "Tes 12 345 € restent."
    us.record_request(journal, KEY, SESSION, "pA", "tA", draft)
    us.record_request(journal, KEY, ELSEWHERE, "pB", "tB", draft)
    with pytest.raises(us.AmbiguousHandshake, match="deux sessions"):
        us.find_handshake(journal, KEY, draft, us.consumed_handshakes(journal))
    bound = us.find_handshake(journal, KEY, draft, session=SESSION)
    assert bound is not None and bound.session_id == SESSION


def test_review2_an_unbound_bridge_takes_a_draft_of_one_session(journal: AuditJournal) -> None:
    draft = "Tes 12 345 € restent."
    first = us.record_request(journal, KEY, SESSION, "pA", "tA", draft)
    second = us.record_request(journal, KEY, SESSION, "pA", "tA2", draft)  # the same session
    other = us.record_request(journal, KEY, ELSEWHERE, "pB", "tB", draft)
    found = us.find_handshake(journal, KEY, draft, {other})  # the other one already served
    assert found is not None and (found.id, found.session_id) == (second, SESSION)
    assert first != second


def test_a_malformed_handshake_is_skipped(journal: AuditJournal) -> None:
    draft = "Tes 25 000 €."
    digest = us.draft_digest(KEY, draft)
    base = {"type": "verification_demandee", "id": "h", "session_id": SESSION, "prompt_id": "p"}
    for payload in [
        {**base, "type": "autre"},
        {**base, "tool_use_id": None, "brouillon": digest},
        {**base, "tool_use_id": "t", "session_id": "a b", "brouillon": digest},
    ]:
        journal.append(
            actor="interface",
            event="DECISION",
            request_id=us.REQUEST_PREFIX,
            payload=us.seal(KEY, payload),
        )
    journal.append(
        actor="interface",
        event="DECISION",
        request_id=us.REQUEST_PREFIX,
        payload={**base, "tool_use_id": "t", "brouillon": digest},  # unsealed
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
    with pytest.raises(ValueError, match="prompt_id"):  # finding 6: never compared to ""
        us.verified([{**good, "prompt_id": ""}], KEY, None, answer)


def test_the_bridge_verifications_are_read_by_session_and_sealed(journal: AuditJournal) -> None:
    for session, handshake in ((SESSION, "h1"), (ELSEWHERE, "h2")):
        found = us.Handshake(handshake, session, "p", "t", "d")
        us.record_verification(journal, KEY, found, {"nombres": 0}, ok=True, source="pont")
    journal.append(
        actor="interface",
        event="DECISION",
        request_id=f"{us.VERIFIED_PREFIX}{SESSION}:y",
        payload={"type": "verification", "session_id": SESSION, "poignee": "h3"},  # forged
    )
    assert [p["poignee"] for p in us.verifications(journal, ELSEWHERE, KEY)] == ["h2"]
    assert [p["poignee"] for p in us.verifications(journal, SESSION, KEY)] == ["h1"]
    assert us.consumed_handshakes(journal) == {"h1", "h2", "h3"}  # used up even if forged
    assert us.consumed_handshakes(journal, ELSEWHERE) == {"h2"}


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

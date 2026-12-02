"""The text of a turn read from the transcript, and whether it shows a figure (B360, ADR-076).

Review of B360: the Stop hook checked only ``last_assistant_message`` and found figures with the
number reader, so a figure written before a tool call, or one the reader skips (``Loyer:850€``,
``③``, ``Ⅻ``), ended a turn unchecked. The transcripts here are built by the test, in the format
the module assumes (``A_VERIFIER`` on the user's PC, ADR-076).
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from core.verification import turn_text as tt


def user(content: Any, **extra: Any) -> dict[str, Any]:
    return {
        "type": "user",
        "isSidechain": False,
        "message": {"role": "user", "content": content},
    } | extra


def assistant(*blocks: dict[str, Any], **extra: Any) -> dict[str, Any]:
    message = {"role": "assistant", "content": list(blocks)}
    return {"type": "assistant", "isSidechain": False, "message": message} | extra


def text(value: str) -> dict[str, Any]:
    return {"type": "text", "text": value}


TOOL_USE = {"type": "tool_use", "id": "t1", "name": "mcp__cerveau-plateforme__appeler", "input": {}}
TOOL_RESULT = [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]


def write(tmp_path: Path, *entries: dict[str, Any] | str, tail: str = "\n") -> str:
    path = tmp_path / "transcript.jsonl"
    lines = [e if isinstance(e, str) else json.dumps(e, ensure_ascii=False) for e in entries]
    path.write_text("\n".join(lines) + tail, encoding="utf-8")
    return str(path)


TURN = [
    user("Ancienne question ?"),
    assistant(text("Ancienne réponse : 1 €.")),
    user("Combien vaut mon PEA ?", promptId="p2"),
    {"type": "attachment", "attachment": {"type": "hook_success"}},
    assistant({"type": "thinking", "thinking": "…"}, text("Je regarde : 99 999 €.")),
    assistant(TOOL_USE),
    user(TOOL_RESULT),
    user("<system-reminder>3</system-reminder>", isMeta=True),
    assistant(text("x"), isSidechain=True),
    "",
    assistant(text("Ton PEA vaut 12 500 €.")),
]


def test_the_turn_is_every_text_block_since_the_last_prompt(tmp_path: Path) -> None:
    path = write(tmp_path, *TURN)
    assert tt.turn_text(path, "Ton PEA vaut 12 500 €.") == (
        "Je regarde : 99 999 €.\nTon PEA vaut 12 500 €."
    )


def test_a_prompt_of_text_blocks_starts_the_turn(tmp_path: Path) -> None:
    path = write(tmp_path, user([{"type": "text", "text": "Et ça ?"}]), assistant(text("3 €.")))
    assert tt.turn_text(path, " 3 €. ") == "3 €."


def test_a_turn_with_no_text_yet_is_empty(tmp_path: Path) -> None:
    assert tt.turn_text(write(tmp_path, user("Bonjour"), assistant(TOOL_USE)), "") == ""


@pytest.mark.parametrize(
    ("entries", "last", "error"),
    [
        (TURN, "Autre chose", "en retard"),
        ([*TURN[:-1]], "Ton PEA vaut 12 500 €.", "en retard"),
        ([assistant(text("3 €."))], "3 €.", "introuvable"),
        ([user("q"), '{"type": "assistant", cassé'], "", "illisible"),
        ([user("q"), {"type": "assistant", "message": "x"}], "", "sans message"),
        ([user("q"), {"type": "assistant", "message": {"content": "x"}}], "", "format inconnu"),
        ([user("q"), assistant("x")], "", "format inconnu"),  # type: ignore[arg-type]
        ([user("q"), assistant({"type": "text", "text": 3})], "", "format inconnu"),
        ([user(None)], "", "format inconnu"),
        ([user(["x"])], "", "format inconnu"),
    ],
)
def test_a_transcript_that_does_not_fit_raises(
    tmp_path: Path, entries: list[Any], last: str, error: str
) -> None:
    with pytest.raises(tt.TranscriptError, match=error):
        tt.turn_text(write(tmp_path, *entries), last)


def test_an_unfinished_last_line_means_a_lagging_transcript(tmp_path: Path) -> None:
    path = write(tmp_path, user("q"), assistant(text("3 €.")), '{"type": "assi', tail="")
    with pytest.raises(tt.TranscriptError, match="en cours d'écriture"):
        tt.turn_text(path, "3 €.")


@pytest.mark.parametrize(("path", "last"), [(None, ""), ("", ""), ("x", None)])
def test_missing_fields_raise(path: object, last: object) -> None:
    with pytest.raises(tt.TranscriptError, match="absent"):
        tt.turn_text(path, last)


def test_an_unreadable_transcript_raises(tmp_path: Path) -> None:
    with pytest.raises(tt.TranscriptError, match="illisible"):
        tt.turn_text(str(tmp_path / "absent.jsonl"), "")


def test_a_long_transcript_is_read_backwards_within_a_bound(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    filler = [assistant(text("rien")) for _ in range(200)]
    path = write(tmp_path, user("q"), *filler, assistant(text("3 €.")))
    monkeypatch.setattr(tt, "CHUNK", 64)
    assert tt.turn_text(path, "3 €.").endswith("rien\n3 €.")
    monkeypatch.setattr(tt, "MAX_BYTES", 1000)
    with pytest.raises(tt.TranscriptError, match="introuvable"):
        tt.turn_text(path, "3 €.")


def said(value: str, message_id: object = None) -> dict[str, Any]:
    entry = assistant(text(value))
    if message_id is not None:
        entry["message"]["id"] = message_id
    return entry


COMPACTED = [
    {"type": "system", "subtype": "compact_boundary", "content": "Conversation compacted"},
    user(
        "This session is being continued from a previous conversation …",
        isCompactSummary=True,
        isVisibleInTranscriptOnly=True,
    ),
]


def test_review2_an_automatic_compaction_mid_turn_hides_nothing(tmp_path: Path) -> None:
    """Second review, finding B: the compaction's summary is a ``user`` line without ``isMeta``,
    and was taken for the prompt: « 99 999 € » written before it went unchecked."""
    entries = [user("Combien ?"), said("Tu as 99 999 € de côté."), assistant(TOOL_USE)]
    entries += [user(TOOL_RESULT), *COMPACTED, assistant(TOOL_USE), user(TOOL_RESULT)]
    path = write(tmp_path, *entries, said("Voilà."))
    shown = tt.turn_text(path, "Voilà.")
    assert shown == "Tu as 99 999 € de côté.\nVoilà." and tt.needs_check(shown)


@pytest.mark.parametrize(
    "tail",
    [
        [assistant(TOOL_USE), user(TOOL_RESULT)],  # stopped after a tool's result
        [user("<system-reminder>x</system-reminder>", isMeta=True)],
    ],
)
def test_review2_a_transcript_that_stops_before_claude_s_last_message_lags(
    tmp_path: Path, tail: list[dict[str, Any]]
) -> None:
    """Second review, finding H: the file had « Voilà. », then a tool call, and not yet
    « 99 999 € » nor the final « Voilà. »: its end matched ``last_assistant_message``."""
    path = write(tmp_path, user("Combien ?"), said("Voilà."), *tail)
    with pytest.raises(tt.TranscriptError, match="en retard"):
        tt.turn_text(path, "Voilà.")


@pytest.mark.parametrize(
    ("entries", "last", "shown"),
    [
        ([said("A", "m1"), said("B", "m1")], "A B", "A\nB"),  # one message over two lines
        ([said("A", "m0"), said("B", "m1")], "B", "A\nB"),
        ([said("A", 5), said("B", 5)], "B", "A\nB"),  # no usable id: the last line alone
        ([said("A"), said("B")], "B", "A\nB"),
    ],
)
def test_review2_the_whole_last_message_is_last_assistant_message(
    tmp_path: Path, entries: list[dict[str, Any]], last: str, shown: str
) -> None:
    path = write(tmp_path, user("Combien ?"), *entries)
    assert tt.turn_text(path, last) == shown


@pytest.mark.parametrize(
    ("entries", "last"),
    [
        ([said("A", "m1"), said("B", "m1")], "B"),  # only the end of the last message
        ([said("Tu as 3 €. Voilà.", "m1")], "Voilà."),
        ([said("A", "m0"), said("B", "m1"), said("C", "m0")], "B C"),
    ],
)
def test_review2_a_last_message_that_differs_lags(
    tmp_path: Path, entries: list[dict[str, Any]], last: str
) -> None:
    with pytest.raises(tt.TranscriptError, match="en retard"):
        tt.turn_text(write(tmp_path, user("Combien ?"), *entries), last)


@pytest.mark.parametrize(
    "shown",
    [
        "Loyer:850€",
        "Prix :25000 €",
        "x:25000",
        "Tu touches 2500/mois",
        "1/3 de ton capital",
        "ratio 3/4",
        "soit EUR25000",
        "soit USD1000",
        "Scénario 250 retenu",
        "Total : ③⓪⓪",
        "Total : ЗOO €",  # Cyrillic Ze: the euro sign shows it is an amount
        "Ⅻ mois",
        "Total : 𝟥𝟢𝟢",
        "Total : ٣٠٠",
        "trois cents",
        "mille mercis",
        "twenty-five thousand",
        "un pour cent",
        "une hausse en %",
    ],
)
def test_any_figure_needs_a_check(shown: str) -> None:
    assert tt.needs_check(shown)


@pytest.mark.parametrize("plain", ["Voilà, c'est fait.", "C'est un bon choix pour une fois."])
def test_a_text_without_figure_needs_none(plain: str) -> None:
    assert not tt.needs_check(plain)


@pytest.mark.parametrize(
    "shown",
    [
        "XII mois",  # Roman numerals, two letters or more
        "Ton PEA vaut XII mille euros.",
        "en MMXXVI",
        "le IV",
        "X mois",  # one letter before a unit
        "V €uros",
        "Total : ЗOO",  # look-alike letters: a Cyrillic one among them
        "Total : Зо",
        "lOO euros",  # Latin ones before a unit
        "O pour cent",
        "La moitié de ton capital",  # quantity words
        "un quart de ton épargne",
        "le tiers de ton loyer",
        "le double de ton loyer",
        "le triple",
        "une dizaine de milliers d'euros",
        "des centaines d'euros",
        "une douzaine d'actions",
        "quelques milliers",
        "des millions d'euros",
        "un an et demi",
        "a dozen",
        "half your savings",
        "a quarter",
        "hundreds of euros",
        "thousands",
        "twice as much",
    ],
)
def test_review2_numerals_look_alikes_and_quantity_words_need_a_check(shown: str) -> None:
    """Second review, rest of finding 5: the review's probe ``test_needs_check``."""
    assert tt.needs_check(shown)


@pytest.mark.parametrize(
    "plain",
    [
        "C'est fait, M. Dupont.",  # one letter without a unit
        "IIII, VX et IC ne sont pas des nombres romains.",
        "C'est OK, Il a dit oui ; I think so.",  # look-alikes inside or beside other words
        "Le dossier est clos.",
    ],
)
def test_review2_what_only_looks_like_a_numeral_needs_none(plain: str) -> None:
    assert not tt.needs_check(plain)


def test_the_module_imports_under_isolated_mode_without_site() -> None:
    """The Stop hook imports it with whatever Python runs it."""
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); "
        "from core.verification import turn_text; print(turn_text.needs_check('Ⅻ'))"
    )
    root = Path(tt.__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-c", code, str(root)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "True"

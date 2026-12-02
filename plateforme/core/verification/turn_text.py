"""The text of a turn, as the Stop hook checks it (B360, ADR-076, decision B of 01/12/2026).

``turn_text`` reads the session's transcript (``transcript_path``) backwards and joins every
text block Claude wrote since the user's last prompt, so that a figure shown before a tool call is
checked too, not only the last block (``last_assistant_message``). What the reader relies on is an
assumption about Claude Code's transcript, checked on the user's PC (``A_VERIFIER``, ADR-076): a
JSON object per line; ``type`` ``"assistant"`` with ``message.content`` a list of blocks, the
text ones ``{"type": "text", "text": …}``; ``type`` ``"user"`` for a prompt (``message.content`` a
string, or blocks without ``tool_result``) and for tool results (blocks with ``tool_result``);
``isSidechain`` true for a subagent's lines and ``isMeta`` true for lines Claude Code injects;
``isCompactSummary`` true for the summary a compaction writes as a ``user`` line (second review,
02/12/2026: taken for the prompt, it hid what Claude wrote before an automatic compaction in the
middle of a turn). Any other line type is ignored. Whatever does not fit, a transcript that cannot
be read, or one that lags raises ``TranscriptError``: the hook then refuses the end of the turn, a
false refusal being acceptable. A transcript lags when a ``user`` line comes after Claude's last
message, or when that whole message (its lines of one ``message.id``, else its last line) is not
``last_assistant_message`` (second review: comparing the end only let a file that stopped at an
earlier, identical block pass).

``needs_check`` says whether a text shows a figure at all, without the number reader: any character
with a numeric value (a digit of any script, ``③``, ``Ⅻ``), a currency or percent sign, or a number
word (``trois``, ``mille``; a lone ``un``, ``une`` or ``one`` is an article). Since the second
review (02/12/2026), also: an uppercase Roman numeral used as a number (``XII``, ``IV``, ``X
mois``), letters that pass for digits (``ЗOO``, ``lOO euros``) and quantity words (``moitié``,
``quart``, ``tiers``, ``double``, ``dizaine``, ``centaine``, ``milliers``, ``half``, ``dozen``,
``thousands``…). A false request for a check is acceptable: the bridge then verifies a text
without a figure it reads, and says ``ok``.

Standard library only: the hooks import it.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Final

from core.verification.numbers import figure_char
from core.verification.user_said import normalise_answer
from core.verification.words import word_numbers

LAGGING: Final = "transcript en retard sur la réponse"
CHUNK: Final = 1 << 18
MAX_BYTES: Final = 64 << 20  # read back at most this much to find the turn's start


class TranscriptError(ValueError):
    """The transcript cannot tell the text of the turn: the Stop hook refuses."""


_LETTERS = r"[^\W\d_]"
_ROMAN = re.compile(r"M{0,4}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})")
_UNIT_WORD = (
    r"%|[€$£]|euros?|dollars?|eur|usd|pour\s?cent|percent|ans?|ann[ée]es?|mois|semaines?|jours?"
    r"|heures?|fois|mille|millions?|milliards?|points?|parts?|actions?|titres?|lignes?"
)
_ROMAN_TOKEN = re.compile(
    rf"(?<!{_LETTERS})(?P<token>[MDCLXVI]+)(?!{_LETTERS})(?P<unit>[ \t]*(?i:{_UNIT_WORD})(?!\w))?"
)
# letters that pass for a digit: Latin O o l I, Cyrillic О о З з І і б, Greek Ο ο Ι
_LOOKALIKES = "OolI\u041e\u043e\u0417\u0437\u0406\u0456\u0431\u039f\u03bf\u0399"
_LOOKALIKE_TOKEN = re.compile(rf"(?<!{_LETTERS})[{_LOOKALIKES}]+(?!{_LETTERS})")
_FIGURE_NEIGHBOUR = re.compile(rf"[ \t]*(?:\d|[€$£%]|(?i:{_UNIT_WORD})(?!\w))")
_QUANTITY = re.compile(
    r"(?i)(?<!\w)(?:moiti[ée]s?|demie?s?|quarts?|tiers|doubles?|triples?|quadruples?"
    r"|(?:diz|douz|quinz|vingt|trent|quarant|cinquant|soixant|cent)aines?|milliers?"
    r"|millions|milliards|billions|half|halves|quarters?|dozens?|hundreds|thousands"
    r"|twice|thrice)(?!\w)"
)


def _roman(text: str) -> bool:
    """An uppercase Roman numeral used as a number: two letters or more of a valid form
    (``XII``, ``IV``, ``MMXXVI``), or one letter before a unit (``X mois``, ``V €``)."""
    for found in _ROMAN_TOKEN.finditer(text):
        token = found.group("token")
        if _ROMAN.fullmatch(token) and (len(token) > 1 or found.group("unit")):
            return True
    return False


def _lookalike(text: str) -> bool:
    """Letters that pass for digits: a word of them only before a unit (``lOO euros``), or with
    a Cyrillic or Greek one among two or more (``ЗOO``). Next to a digit or a sign, the digit or
    the sign already asks for a check."""
    for found in _LOOKALIKE_TOKEN.finditer(text):
        word = found.group()
        if (len(word) > 1 and not word.isascii()) or _FIGURE_NEIGHBOUR.match(text, found.end()):
            return True
    return False


def needs_check(text: str) -> bool:
    if any(figure_char(ch) for ch in text):
        return True
    if _roman(text) or _lookalike(text) or _QUANTITY.search(text):
        return True
    return any(
        not (found.single and found.readings[0][0] == 1) for found in word_numbers(text.lower())
    )


def _lines_backwards(path: Path) -> Iterator[bytes]:
    """The lines of ``path`` from the last one, an unfinished last line included."""
    with path.open("rb") as handle:
        handle.seek(0, os.SEEK_END)
        position = handle.tell()
        rest = b""
        read = 0
        while position > 0:
            step = min(CHUNK, position)
            position -= step
            read += step
            if read > MAX_BYTES:
                raise TranscriptError("début du tour introuvable dans le transcript")
            handle.seek(position)
            block = handle.read(step) + rest
            lines = block.split(b"\n")
            rest = lines[0]
            yield from reversed(lines[1:])
        yield rest


def _content(entry: dict[str, Any]) -> object:
    message = entry.get("message")
    if not isinstance(message, dict):
        raise TranscriptError("ligne sans message")
    return message.get("content")


def _texts(entry: dict[str, Any]) -> list[str]:
    content = _content(entry)
    if not isinstance(content, list):
        raise TranscriptError("message de Claude d'un format inconnu")
    found = []
    for block in content:
        if not isinstance(block, dict):
            raise TranscriptError("bloc d'un format inconnu")
        if block.get("type") == "text":
            if not isinstance(block.get("text"), str):
                raise TranscriptError("bloc de texte d'un format inconnu")
            found.append(block["text"])
    return found


def _is_prompt(entry: dict[str, Any]) -> bool:
    content = _content(entry)
    if isinstance(content, str):
        return True
    if not isinstance(content, list) or not all(isinstance(b, dict) for b in content):
        raise TranscriptError("message de l'utilisateur d'un format inconnu")
    return not any(block.get("type") == "tool_result" for block in content)


def _message_id(entry: dict[str, Any]) -> str | None:
    """The API message id of an assistant line whose ``message`` ``_texts`` already read."""
    found = entry["message"].get("id")
    return found if isinstance(found, str) else None


def turn_text(transcript_path: object, last_message: object) -> str:
    """Every text block Claude wrote since the user's last prompt, joined by line breaks."""
    if not isinstance(transcript_path, str) or not transcript_path:
        raise TranscriptError("transcript_path absent")
    if not isinstance(last_message, str):
        raise TranscriptError("last_assistant_message absent")
    blocks: list[str] = []
    final: list[str] | None = None  # the text of Claude's last message, lines of one id joined
    final_id: str | None = None
    try:
        for raw in _lines_backwards(Path(transcript_path)):
            if not raw.strip():
                continue
            try:
                entry = json.loads(raw)
            except ValueError:
                raise TranscriptError("ligne illisible : transcript en cours d'écriture") from None
            if not isinstance(entry, dict) or entry.get("isSidechain") is True:
                continue
            kind = entry.get("type")
            if kind == "assistant":
                texts = _texts(entry)
                blocks[:0] = texts
                if final is None:
                    final, final_id = list(texts), _message_id(entry)
                elif final_id is not None and _message_id(entry) == final_id:
                    final[:0] = texts
                else:
                    final_id = None
            elif kind == "user":
                # injected by Claude Code: a reminder (isMeta), a compaction's summary
                injected = entry.get("isMeta") is True or entry.get("isCompactSummary") is True
                prompt = not injected and _is_prompt(entry)
                if final is None:  # Claude answered after it: the file has not caught up yet
                    raise TranscriptError(LAGGING)
                final_id = None
                if prompt:
                    break
        else:
            raise TranscriptError("début du tour introuvable dans le transcript")
    except OSError as exc:
        raise TranscriptError(f"transcript illisible ({type(exc).__name__})") from None
    if normalise_answer("\n".join(final or ())) != normalise_answer(last_message):
        raise TranscriptError(LAGGING)
    return "\n".join(blocks)


__all__ = ["CHUNK", "LAGGING", "MAX_BYTES", "TranscriptError", "needs_check", "turn_text"]

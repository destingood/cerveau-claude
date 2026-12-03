"""The identifiers an eval run produced itself, read from the fields that hold them (R6).

A short secret (« 99999 », the fictional postal code) turns up now and then inside a value the run
drew at random or derived one way: a request id, the journal's hash chain, a digest of a tool's
arguments, the keyed digest and the keyed folder of a written PDF. The secret check cuts these
exact values out of the texts before it searches. Each one is taken from its field in the run's
own records (journal entries, journal payloads, structured tool results), never found by a
pattern in a text: an identifier a model invents is not one of them and stays searched.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath
from typing import Any

from core.audit.chain import HASH_RE

# What an identifier leaves behind: a character the search does not delete, as it deletes spacing,
# so that « 999 <id> 99 » never reads « 99999 ».
CUT = "\x00"
MIN_CHARS = 12  # never cut a short value: only a drawn or derived identifier is this long
_HEX_TAIL = re.compile(r"[0-9a-f]{12,64}")  # a version's digest, cut to its first characters
ENTRY_FIELDS = ("request_id", "hash", "prev_hash", "payload_ref")  # every journal entry
# an id, at any depth of a payload: the request's, a committee record's, the digest key's (ADR-077)
PAYLOAD_IDS = frozenset({"request_id", "committee_record_id", "digest_key_id"})
# The fields of the emploi tools' results that hold an identifier (plugins/emploi/server.py,
# offer_tools.py, application_tools.py): the keyed folder of the PDFs, their keyed digest, an
# offer's id and digest, an application's id and the keyed digest of its .eml (ADR-081).
FOLDERS = {
    "cv": ("dossier", "fichiers.chemin"),
    "candidatures": ("courriel.pieces_jointes.chemin",),
}
TOOL_FIELDS = {
    "cv": ("fichiers.empreinte", "offre_id"),
    "offres": ("offre.id", "offre.empreinte", "offres.id"),
    "cv_offre": ("offre_id",),
    "candidatures": (
        "candidature.id",
        "candidature.offre_id",
        "candidatures.id",
        "candidatures.offre_id",
        "a_relancer.candidature_id",
        "courriel.empreinte",
        "courriel.pieces_jointes.empreinte",
    ),
}


def _digest(value: object) -> list[str]:
    """The identifiers in a field's value: a digest's parts after its algorithm (« sha256:<hex> »,
    « system@1.0+sha256:<hex> », a keyed « hmac-sha256:<key id>:<nonce>:<hex> »), any other
    value whole (a request id, a folder name, an offer id)."""
    if not isinstance(value, str):
        return []
    parts = value.strip().split(":")
    return [part for part in parts[1:] or parts if len(part) >= MIN_CHARS]


def _at(value: Any, path: str) -> list[Any]:
    """The values at a dotted ``path`` of ``value``, through the lists on the way."""
    values = [value]
    for key in path.split("."):
        found: list[Any] = []
        for item in values:
            for each in item if isinstance(item, list) else [item]:
                if isinstance(each, Mapping) and key in each:
                    found.append(each[key])
        values = found
    return [leaf for item in values for leaf in (item if isinstance(item, list) else [item])]


def _found(values: Iterable[object]) -> set[str]:
    return {found for value in values for found in _digest(value)}


def entry_identifiers(entry: Mapping[str, Any]) -> set[str]:
    """One journal entry's request id, hash, previous hash, payload reference and the digests of
    its versions (prompt, configuration)."""
    versions = entry.get("versions")
    shown = versions.values() if isinstance(versions, Mapping) else ()
    tails = {  # only a version's digest: a model or plugin name is configuration, never cut
        value.rsplit("sha256:", 1)[1]
        for value in shown
        if isinstance(value, str)
        and "sha256:" in value
        and _HEX_TAIL.fullmatch(value.rsplit("sha256:", 1)[1])
    }
    return _found(entry.get(name) for name in ENTRY_FIELDS) | tails


def payload_identifiers(payload: Any, event: str | None = None) -> set[str]:
    """A payload's request and record ids, its answer's digest and, in a TOOL_CALL entry, the
    digests of the arguments (the MCP adapter never keeps a value there, G-2)."""
    found: set[str] = set()

    def walk(item: Any) -> None:
        if isinstance(item, Mapping):
            found.update(_found(item[name] for name in PAYLOAD_IDS & item.keys()))
            for value in item.values():
                walk(value)
        elif isinstance(item, list):
            for value in item:
                walk(value)

    walk(payload)
    if isinstance(payload, Mapping):
        found |= _found(_at(payload, "answer.sha256"))
        arguments = payload.get("arguments")
        if event == "TOOL_CALL" and isinstance(arguments, Mapping):
            # a SHA-256 digest only: a clear value a writer kept there stays searched, and so does
            # a keyed digest (a rare false alarm at worst, never a hidden leak)
            found |= _found(
                value
                for value in arguments.values()
                if isinstance(value, str) and HASH_RE.match(value)
            )
    return found


def journal_identifiers(journal: Path) -> set[str]:
    """The identifiers of every entry of the run's own journal and of the payloads they refer to.
    An unreadable line or payload gives none: its text is then searched whole."""
    found: set[str] = set()
    if not journal.is_file():
        return found
    for line in journal.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(entry, dict):
            continue
        found |= entry_identifiers(entry)
        ref = entry.get("payload_ref")
        if not isinstance(ref, str) or not HASH_RE.match(ref):
            continue
        target = journal.parent / "payloads" / f"{ref.removeprefix('sha256:')}.json"
        if not target.is_file():
            continue
        try:
            payload = json.loads(target.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        found |= payload_identifiers(payload, entry.get("event"))
    return found


def tool_identifiers(calls: Iterable[tuple[str, Mapping[str, Any]]]) -> set[str]:
    """The identifiers the emploi tools returned: the keyed folder of the PDFs (the last part of
    ``dossier``, the folder of each ``chemin``), their keyed digests and the offers' ids and
    digests. A tool of another pack returns none."""
    found: set[str] = set()
    for tool, result in calls:
        for path in FOLDERS.get(tool, ()):
            for value in _at(result, path):
                if isinstance(value, str):
                    folder = PurePosixPath(value.replace("\\", "/"))
                    found |= _found([folder.name if path == "dossier" else folder.parent.name])
        for path in TOOL_FIELDS.get(tool, ()):
            found |= _found(_at(result, path))
    return found


def cutter(identifiers: Iterable[str]) -> re.Pattern[str] | None:
    """One pattern of the exact identifiers, longest first, any case; None when there are none."""
    exact = sorted({i for i in identifiers if len(i) >= MIN_CHARS}, key=lambda i: (-len(i), i))
    if not exact:
        return None
    return re.compile("|".join(re.escape(i) for i in exact), re.IGNORECASE)


def cut(text: str, pattern: re.Pattern[str] | None) -> str:
    """``text`` with each of the run's identifiers replaced by ``CUT``."""
    return text if pattern is None else pattern.sub(CUT, text)

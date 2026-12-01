"""Hook of the Claude Code eval bench (ADR-074, B366): only the judge subagent writes a verdict.

A run of the bench lives in ``var/evals/claude-code/<run>/``; its verdicts are
``verdicts/jNN.json``, each written by one subagent ``juge-evals`` (``.claude/agents``,
``model: sonnet``) after it opened ``juge/jNN.md``.

PreToolUse, every tool (matcher ``*``):

- the judge subagent may only Read one judge file of the last prepared run (its label, journaled
  at the first reading) and Write, once, the verdict of that same label; every other tool or
  path is refused to it;
- nobody else writes in ``verdicts/``, ``juge/`` or ``anonymes.json`` of a run;
- no shell command, from anyone: runs inside the bench, names a path inside a run's folder (as
  written or with its links resolved, ``//``, ``/./``, ``..`` and case folded), carries a glob
  that could reach one (any run), names the bench with an expansion (``? [ * $ ` % { ( +``),
  « verd », a link verb or a short name (``~1``), names ``verdicts/``, or makes a link to the
  bench or one of its parents;
- ``juge-evals`` is never launched with a ``model`` parameter, nor while
  ``CLAUDE_CODE_SUBAGENT_MODEL_FORCE`` or ``CLAUDE_CODE_SUBAGENT_MODEL`` is set.

PostToolUse, Write: the judge's verdict is journaled by the digest of the content it sent, when
the file holds exactly that content (``core/evals/claude_code_journal.py``).

The judge is told apart by the fields Claude Code adds to a hook's input inside a subagent
(hooks reference, https://code.claude.com/docs/en/hooks, read 2026-12-01): « When a subagent
calls a tool, tool events such as PreToolUse and PostToolUse fire the same configured hooks as
in the main conversation, and the input carries the agent_id and agent_type common input fields
that identify the subagent. » ``agent_type`` alone is also set for a session started with
``--agent``: the judge is a call with an ``agent_id`` and ``agent_type`` ``juge-evals``.

What this does NOT stop: code the session runs (``python x.py``, a build script) can write a
verdict file and append journal entries with the judge's fields through the journal API; the
session also writes the message that launches the judge. The guarantee holds against writes
through Claude Code's tools only; the judge launched by code (B367) would close the rest.
Stdlib only, fail-closed.
"""

from __future__ import annotations

import fnmatch
import os
import posixpath
import re
import sys
from pathlib import Path
from typing import Any

import _common as c

JUDGE = "juge-evals"
BENCH = "var/evals/claude-code"
VERDICTS = "verdicts"
JUDGE_DIR = "juge"
LABELS = "anonymes.json"
SHELL_TOOLS = frozenset({"Bash", "PowerShell"})
WRITE_TOOLS = frozenset({"Write", "Edit", "MultiEdit", "NotebookEdit"})
AGENT_TOOLS = frozenset({"Agent", "Task"})  # Task: the former name of the Agent tool
MODEL_ENV = ("CLAUDE_CODE_SUBAGENT_MODEL_FORCE", "CLAUDE_CODE_SUBAGENT_MODEL")
_RUN = r"[0-9]{8}T[0-9]{6}-[0-9a-f]{6}"
_FLAGS = re.IGNORECASE if c.IS_WINDOWS else 0
_VERDICT_FILE = re.compile(rf"^{BENCH}/({_RUN})/{VERDICTS}/(j[0-9]{{2,}})\.json$", _FLAGS)
_JUDGE_FILE = re.compile(rf"^{BENCH}/({_RUN})/{JUDGE_DIR}/(j[0-9]{{2,}})\.md$", _FLAGS)
_PROTECTED = re.compile(
    rf"(^|/)evals/claude-code/[^/]+/({VERDICTS}|{JUDGE_DIR}|anonymes\.json)(/|$)"
)
_IN_RUN = re.compile(r"(^|/)evals/claude-code/[^/]")  # anything inside a run's folder
_IN_BENCH = re.compile(r"(^|/)evals/claude-code(/|$)")
_BENCH_NAME = re.compile(r"(^|/)claude-code(/|$)")
_SHORT_NAME = re.compile(r"^[^/~]{1,8}~[0-9]+(\.[^/]{0,3})?$")  # Windows 8.3: CLAUDE~1, VERDIC~1
_TOKENS = re.compile(r"[\s;&|<>()=,]+")
_GLOB = "*?["
EXPANSIONS = "?[*$`%{(+"  # globs, variables, substitutions, cmd variables, braces, concatenation
_LINK = re.compile(r"(^|[\s;&|(])(ln|mklink|cp\s+-\w*s)(\s|$)|symboliclink|junction|hardlink")

WRITE_REASON = (
    f"seul le sous-agent {JUDGE} écrit un verdict, et personne n'écrit les fichiers de juge ni "
    "leur table (ADR-074, B366)"
)
JUDGE_REASON = (
    f"le sous-agent {JUDGE} lit son seul fichier {JUDGE_DIR}/jNN.md du dernier run préparé, puis "
    f"écrit une fois, par Write, {VERDICTS}/jNN.json de la même étiquette ; aucun autre outil ni "
    "chemin, aucun lien symbolique (ADR-074, B366)"
)
SHELL_REASON = (
    f"commande refusée : aucune commande ne touche le dossier d'un run de {BENCH} ni ses verdicts, "
    "ne l'atteint par un glob, une expansion, un lien ou un nom court, ni ne s'y exécute "
    "(ADR-074, B366) ; passer par `cerveau evals`"
)


# --- paths ----------------------------------------------------------------------------------------


def lexical(path: str, cwd: str | None) -> str:
    """Absolute and '/'-separated, '//', '/./' and '..' folded, links NOT resolved; Windows'
    trailing dots, spaces and streams cut (on every system: stricter)."""
    text = path.strip().strip("'\"").replace("\\", "/")
    if c.IS_WINDOWS:
        text = c._MSYS_DRIVE.sub(lambda m: f"{m.group(1)}:/", text)
    if text.startswith("~"):
        text = os.path.expanduser(text).replace("\\", "/")
    if not (text.startswith("/") or c._WIN_DRIVE.match(text)):
        base = str(cwd or c.ROOT).replace("\\", "/").rstrip("/")
        text = f"{base}/{text}"
    drive = ""
    if c._WIN_DRIVE.match(text):
        drive, text = text[:2], text[2:]
    text = re.sub(r"/+", "/", text)
    parts = [part.split(":", 1)[0].rstrip(". ") for part in posixpath.normpath(text).split("/")]
    return drive + "/".join(parts)


def views(path: str, cwd: str | None) -> tuple[str, str]:
    """The path as written and with its links resolved, case-folded."""
    return lexical(path, cwd).casefold(), c.normalise(path, cwd).casefold()


def _found(pattern: re.Pattern[str], seen: tuple[str, ...]) -> bool:
    """Whether a view matches, read below the project root when it lies inside: a checkout
    placed under a folder named like the bench changes nothing."""
    root = c.root_norm().casefold().rstrip("/")
    tails = (v[len(root) :] if v == root or v.startswith(root + "/") else v for v in seen)
    return any(pattern.search(tail) for tail in tails)


def _named_file(target: str, cwd: str | None, pattern: re.Pattern[str]) -> tuple[str, str] | None:
    """(run, label) when the path is a file of ``pattern`` in this project, named without a
    link or through another root."""
    real = c.normalise(target, cwd)
    rel = c.relative_to_root(real)
    found = pattern.fullmatch(rel or "")
    if found is None:
        return None
    named = lexical(target, cwd)
    roots = {c.root_norm().rstrip("/"), lexical(str(c.ROOT), None).rstrip("/")}
    fold = str.casefold if c.IS_WINDOWS else str
    if not any(fold(named) == fold(f"{root}/{rel}") for root in roots):
        return None
    run = found.group(1)
    return f"{run[:8]}T{run[9:]}", found.group(2).casefold()


def verdict_file(target: str, cwd: str | None) -> tuple[str, str] | None:
    return _named_file(target, cwd, _VERDICT_FILE)


def judge_file(target: str, cwd: str | None) -> tuple[str, str] | None:
    return _named_file(target, cwd, _JUDGE_FILE)


def protected(target: str, cwd: str | None) -> bool:
    """Whether the path, as written or once its links are resolved, is a verdict, a judge file
    or a judge table of a run."""
    return _found(_PROTECTED, views(target, cwd))


def _glob_part(pattern: str, name: str) -> bool:
    if name == "<run>":  # any run: a glob reaches it, a literal must be a run identifier
        return any(ch in pattern for ch in _GLOB) or re.fullmatch(_RUN, pattern, re.I) is not None
    return fnmatch.fnmatchcase(name, pattern)


def _glob_parts(parts: list[str], pattern: list[str]) -> bool:
    if not pattern:
        return not parts
    head, rest = pattern[0], pattern[1:]
    if head == "**":
        return any(_glob_parts(parts[i:], rest) for i in range(len(parts) + 1))
    return bool(parts) and _glob_part(head, parts[0]) and _glob_parts(parts[1:], rest)


def glob_reaches(token: str, cwd: str | None) -> bool:
    """Whether a glob could expand to a run's folder or anything the bench protects, any run."""
    if not any(ch in token for ch in _GLOB):
        return False
    pattern = [p for p in lexical(token, cwd).casefold().split("/") if p]
    root = [p for p in c.root_norm().casefold().split("/") if p] + BENCH.split("/") + ["<run>"]
    samples = [
        root,
        [*root, VERDICTS],
        [*root, VERDICTS, "j01.json"],
        [*root, JUDGE_DIR],
        [*root, JUDGE_DIR, "j01.md"],
        [*root, LABELS],
    ]
    return any(_glob_parts(sample, pattern) for sample in samples)


def _looks_protected_name(token: str) -> bool:
    """A glob component that could be ``verdicts`` with 4 literal characters or more, or a
    Windows short name of a path or of ``claude-code`` / ``verdicts``."""
    for part in token.replace("\\", "/").casefold().split("/"):
        literal = sum(ch not in _GLOB for ch in part)
        if any(ch in part for ch in _GLOB) and literal >= 4 and fnmatch.fnmatchcase(VERDICTS, part):
            return True
        is_path = "/" in token.replace("\\", "/")
        if _SHORT_NAME.match(part) and (is_path or part[:6] in ("claude", "verdic")):
            return True
    return False


# --- decisions ------------------------------------------------------------------------------------


def acting_agent(hook_input: dict[str, Any]) -> str | None:
    """The subagent whose call this is (``agent_id`` and ``agent_type``), or None."""
    agent_id, agent_type = hook_input.get("agent_id"), hook_input.get("agent_type")
    if isinstance(agent_id, str) and agent_id.strip() and isinstance(agent_type, str):
        return agent_type.strip()
    return None


def inside_bench(cwd: str | None) -> bool:
    return bool(cwd) and _found(_IN_BENCH, views(str(cwd), None))


def shell_reason(command: str, cwd: str | None) -> str | None:
    if inside_bench(cwd):
        return SHELL_REASON
    unquoted = command.replace("'", "").replace('"', "").casefold()
    variants = (unquoted.replace("\\", "/"), unquoted.replace("\\", ""))
    named = False
    linking = any(_LINK.search(text) for text in variants)
    bench = lexical(BENCH, None).casefold()
    for text in variants:
        if f"/{VERDICTS}" in text or f"{VERDICTS}/" in text:
            return SHELL_REASON
        for token in filter(None, _TOKENS.split(text)):
            seen = views(token, cwd)
            if _found(_IN_RUN, seen) or glob_reaches(token, cwd) or _looks_protected_name(token):
                return SHELL_REASON
            named = named or _found(_BENCH_NAME, (*seen, token))
            if linking and any(bench == v or bench.startswith(v.rstrip("/") + "/") for v in seen):
                return SHELL_REASON  # a link to the bench or to one of its parents
    if named and ("verd" in unquoted or linking or any(ch in command for ch in EXPANSIONS)):
        return SHELL_REASON
    return None


def agent_reason(tool_input: dict[str, Any]) -> str | None:
    kind = str(tool_input.get("subagent_type") or "").strip().casefold()
    if kind.rsplit(":", 1)[-1] != JUDGE:
        return None
    model = tool_input.get("model")
    if model is not None and str(model).strip():
        return (
            f"{JUDGE} lancé avec model={str(model)[:40]!r} : ce paramètre remplacerait le modèle "
            "du fichier de l'agent (ADR-074, B366) ; relancer sans paramètre model"
        )
    forced = [name for name in MODEL_ENV if os.environ.get(name, "").strip()]
    if forced:
        return (
            f"{JUDGE} lancé alors que {', '.join(forced)} est défini : la variable peut remplacer "
            "le modèle du fichier de l'agent (ADR-074, B366) ; la retirer de l'environnement"
        )
    return None


def decide(
    tool_name: str, tool_input: dict[str, Any], cwd: str | None, agent: str | None = None
) -> tuple[str, str | None]:
    """Return (target, reason) for a call of anyone but the judge; None when it is allowed."""
    if agent == JUDGE:
        return tool_name, f"{tool_name} : {JUDGE_REASON}"  # the judge goes through judge_decide
    if tool_name in SHELL_TOOLS:
        command = tool_input.get("command")
        if not isinstance(command, str):
            return str(tool_input), "commande absente ou illisible : refus par précaution"
        return command, shell_reason(command, cwd)
    if tool_name in AGENT_TOOLS:
        return str(tool_input.get("subagent_type", "")), agent_reason(tool_input)
    if tool_name in WRITE_TOOLS:
        target = tool_input.get("file_path") or tool_input.get("notebook_path")
        if not isinstance(target, str) or not target.strip():
            return str(tool_input), "chemin cible absent ou illisible : refus par précaution"
        return target, f"{target} : {WRITE_REASON}" if protected(target, cwd) else None
    return tool_name, None


# --- the judge's state, in the journal -----------------------------------------------------------


def _bench_journal() -> tuple[Any, Any]:
    if str(c.ROOT) not in sys.path:
        sys.path.insert(0, str(c.ROOT))
    from core.audit.chain import AuditJournal, default_journal_path
    from core.evals import claude_code_journal as ccj

    return ccj, AuditJournal(default_journal_path(c.ROOT))


def _versions() -> dict[str, str]:
    from core.audit.chain import sha256_ref

    settings = c.ROOT / ".claude" / "settings.json"
    return {"config": sha256_ref(settings.read_bytes())} if settings.exists() else {}


def _origin(hook_input: dict[str, Any]) -> dict[str, str]:
    keys = ("agent_id", "agent_type", "session_id", "tool_use_id")
    return {key: str(hook_input.get(key, ""))[:120] for key in keys}


def _current_run(ccj: Any, journal: Any, run: str) -> str | None:
    """Why ``run`` is not the last prepared run with an untouched table, or None."""
    prepared = ccj.latest_prepared(journal)
    if prepared is None or prepared.get("run") != run:
        return "ce n'est pas le dernier run préparé (`cerveau evals preparer-juge`)"
    table = c.ROOT / BENCH / run / LABELS
    if not table.is_file() or ccj.sha256(table.read_text(encoding="utf-8")) != prepared.get(
        "anonymes"
    ):
        return "table du juge absente ou modifiée depuis sa préparation"
    return None


def _already_written(entries: list[dict[str, Any]], label: str, agent_id: str) -> bool:
    """Whether this label or this judge already has a journaled verdict: one each."""
    return any(p.get("etiquette") == label or p.get("agent_id") == agent_id for p in entries)


def judge_decide(
    hook_input: dict[str, Any], tool_name: str, tool_input: dict[str, Any], cwd: str | None
) -> tuple[str, str | None]:
    """The judge: one Read of its judge file (bound to it in the journal), one Write of the
    verdict of that label; nothing else."""
    target = tool_input.get("file_path")
    if tool_name not in ("Read", "Write") or not isinstance(target, str):
        return tool_name, f"{tool_name} : {JUDGE_REASON}"
    found = (judge_file if tool_name == "Read" else verdict_file)(target, cwd)
    if found is None:
        return target, f"{target} : {JUDGE_REASON}"
    run, label = found
    agent_id = str(hook_input["agent_id"])
    ccj, journal = _bench_journal()
    if why := _current_run(ccj, journal, run):
        return target, f"{target} : {why} (B366)"
    bound = ccj.readings(journal, run)
    mine = {lab for lab, aid in bound if aid == agent_id}
    if tool_name == "Read":
        if mine - {label} or any(lab == label and aid != agent_id for lab, aid in bound):
            return target, f"{target} : un juge, une étiquette ; {JUDGE_REASON}"
        if not mine:
            ccj.journal_reading(
                journal, run, label, versions=_versions(), origin=_origin(hook_input)
            )
        return target, None
    if mine != {label}:
        return target, f"{target} : pas le fichier de juge que ce juge a lu ; {JUDGE_REASON}"
    if _already_written(ccj.verdict_entries(journal, run), label, agent_id):
        return target, f"{target} : verdict déjà écrit ; {JUDGE_REASON}"
    if c.path_exists(c.normalise(target, cwd)):
        return target, f"{target} : le fichier existe déjà ; {JUDGE_REASON}"
    return target, None


def record(hook_input: dict[str, Any], tool_input: dict[str, Any], cwd: str | None) -> None:
    """PostToolUse: journal the verdict the judge has just written, by the content it sent."""
    target = tool_input.get("file_path")
    if str(hook_input.get("tool_name")) != "Write" or acting_agent(hook_input) != JUDGE:
        return
    found = verdict_file(target, cwd) if isinstance(target, str) else None
    if found is None:
        return
    run, label = found
    sent = str(tool_input.get("content", "")).replace("\r\n", "\n")
    try:
        on_disk = Path(c.normalise(str(target), cwd)).read_text(encoding="utf-8")
        ccj, journal = _bench_journal()
        agent_id = str(hook_input["agent_id"])
        if on_disk != sent:
            error = "le fichier ne contient pas ce que le juge a envoyé"
        elif (label, agent_id) not in ccj.readings(journal, run):
            error = "ce juge n'a pas lu le fichier de juge de cette étiquette"
        elif _already_written(ccj.verdict_entries(journal, run), label, agent_id):
            error = "verdict déjà journalisé pour ce juge ou cette étiquette"
        else:
            ccj.journal_verdict(
                journal, run, label, sent, versions=_versions(), origin=_origin(hook_input)
            )
            return
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    sys.stderr.write(
        f"Verdict {label} non journalisé ({error}) : la notation le refusera (B366).\n"
    )
    sys.exit(2)


def main() -> None:
    hook_input = c.read_hook_input()
    tool_input = hook_input.get("tool_input")
    if not isinstance(tool_input, dict):
        c.deny(hook_input, str(tool_input), "entrée d'outil illisible : refus par précaution")
    cwd = hook_input.get("cwd") or None
    if cwd is not None and not isinstance(cwd, str):
        c.deny(hook_input, str(cwd), "répertoire courant illisible : refus par précaution")
    if hook_input.get("hook_event_name") == "PostToolUse":
        record(hook_input, tool_input, cwd)
        return
    tool_name = str(hook_input.get("tool_name", ""))
    if acting_agent(hook_input) == JUDGE:
        target, reason = judge_decide(hook_input, tool_name, tool_input, cwd)
    else:
        target, reason = decide(tool_name, tool_input, cwd)
    if reason:
        c.deny(hook_input, target, reason)


if __name__ == "__main__":
    c.run_fail_closed(main)

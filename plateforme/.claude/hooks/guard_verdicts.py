"""Hook of the Claude Code eval bench (ADR-074, B366): only the judge subagent writes a verdict.

A verdict is ``var/evals/claude-code/<run>/verdicts/jNN.json``, written by the subagent
``juge-evals`` (``.claude/agents/juge-evals.md``, ``model: sonnet``).

- PreToolUse, Edit|Write|NotebookEdit: a write into a ``verdicts/`` folder of the bench is refused,
  except a Write by ``juge-evals`` that creates its verdict (never rewrites it, never through a
  symbolic link). ``juge-evals`` writes nowhere else.
- PreToolUse, Bash|PowerShell, from anyone: a command that names a ``verdicts/`` folder, a glob
  that could reach one, a variable or brace expansion in a bench path, a bench path with the word
  « verd… », or that runs inside the bench and speaks of verdicts or expands names, is refused.
- PreToolUse, Agent|Task: launching ``juge-evals`` with a ``model`` parameter is refused: the
  parameter would replace the ``model`` of the subagent's file (ADR-074).
- PostToolUse, Write: once ``juge-evals`` has written its verdict, its digest is journaled
  (``core/evals/claude_code_journal.py``); scoring refuses a verdict without that one entry.

The judge is told apart by the fields Claude Code adds to a hook's input inside a subagent
(hooks reference, https://code.claude.com/docs/en/hooks, read 2026-12-01): « When a subagent
calls a tool, tool events such as PreToolUse and PostToolUse fire the same configured hooks as
in the main conversation, and the input carries the agent_id and agent_type common input fields
that identify the subagent. » ``agent_type`` alone is also set for a session started with
``--agent``: the judge is a call with an ``agent_id`` and ``agent_type`` ``juge-evals``.

Known limit: a script (``python x.py``) can still write a file the shell rule does not see; the
verdict it writes has no journal entry and scoring refuses it. Stdlib only, fail-closed.
"""

from __future__ import annotations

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
SHELL_TOOLS = frozenset({"Bash", "PowerShell"})
WRITE_TOOLS = frozenset({"Write", "Edit", "MultiEdit", "NotebookEdit"})
AGENT_TOOLS = frozenset({"Agent", "Task"})  # Task: the former name of the Agent tool
_FLAGS = re.IGNORECASE if c.IS_WINDOWS else 0
_VERDICT_FILE = re.compile(
    rf"^{BENCH}/([0-9]{{8}}T[0-9]{{6}}-[0-9a-f]{{6}})/{VERDICTS}/(j[0-9]{{2,}})\.json$", _FLAGS
)
_IN_VERDICTS = re.compile(rf"(^|/)evals/claude-code/[^/]+/{VERDICTS}(/|$)")
_IN_BENCH = re.compile(r"(^|/)evals/claude-code(/|$)")
_SAMPLE = f"{BENCH}/20000101T000000-000000/{VERDICTS}"
GLOB_SAMPLES = (_SAMPLE, f"{_SAMPLE}/j01.json")
_TOKENS = re.compile(r"[\s;&|<>()]+")
_EXPANSIONS = "$`%{"  # variables, substitutions, cmd.exe variables, brace expansion

WRITE_REASON = f"seul le sous-agent {JUDGE} écrit un verdict du banc Claude Code (ADR-074, B366)"
JUDGE_REASON = (
    f"le sous-agent {JUDGE} n'écrit que son verdict : une fois, par Write, dans "
    f"{BENCH}/<run>/{VERDICTS}/jNN.json, sans lien symbolique (ADR-074, B366)"
)
SHELL_REASON = (
    f"commande refusée : seul le sous-agent {JUDGE} écrit un verdict, par Write ; aucune commande "
    f"ne lit ni n'écrit {BENCH}/<run>/{VERDICTS}/ (ADR-074, B366)"
)


def lexical(path: str, cwd: str | None) -> str:
    """Absolute and '/'-separated, '..' folded, links NOT resolved; Windows' trailing dots,
    spaces and streams cut (on every system: stricter)."""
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
    parts = [part.split(":", 1)[0].rstrip(". ") for part in posixpath.normpath(text).split("/")]
    return drive + "/".join(parts)


def touches_verdicts(target: str, cwd: str | None) -> bool:
    """Whether the path, as written or once its links are resolved, lies in a verdicts folder."""
    views = (lexical(target, cwd), c.normalise(target, cwd))
    return any(_IN_VERDICTS.search(view.casefold()) for view in views)


def verdict_file(target: str, cwd: str | None) -> tuple[str, str] | None:
    """(run, label) when the path is a verdict file of this project, named without a link."""
    real = c.normalise(target, cwd)
    rel = c.relative_to_root(real)
    found = _VERDICT_FILE.fullmatch(rel or "")
    if found is None:
        return None
    named = lexical(target, cwd)
    roots = {c.root_norm().rstrip("/"), lexical(str(c.ROOT), None).rstrip("/")}
    fold = str.casefold if c.IS_WINDOWS else str
    if not any(fold(named) == fold(f"{root}/{rel}") for root in roots):
        return None  # a symbolic link on the way, or a path through another root
    run = found.group(1)
    return f"{run[:8]}T{run[9:]}", found.group(2).casefold()


def acting_agent(hook_input: dict[str, Any]) -> str | None:
    """The subagent whose call this is (``agent_id`` and ``agent_type``), or None."""
    agent_id, agent_type = hook_input.get("agent_id"), hook_input.get("agent_type")
    if isinstance(agent_id, str) and agent_id.strip() and isinstance(agent_type, str):
        return agent_type.strip()
    return None


def write_reason(tool_name: str, target: str, cwd: str | None, agent: str | None) -> str | None:
    if agent == JUDGE:
        found = verdict_file(target, cwd)
        creating = found is not None and not c.path_exists(c.normalise(target, cwd))
        return None if tool_name == "Write" and creating else f"{target} : {JUDGE_REASON}"
    return f"{target} : {WRITE_REASON}" if touches_verdicts(target, cwd) else None


def _inside_bench(cwd: str | None) -> bool:
    if not cwd:
        return False
    views = (lexical(cwd, None), c.normalise(cwd))
    return any(_IN_BENCH.search(view.casefold()) for view in views)


def shell_reason(command: str, cwd: str | None) -> str | None:
    unquoted = command.replace("'", "").replace('"', "").casefold()
    variants = (unquoted.replace("\\", "/"), unquoted.replace("\\", ""))
    for text in variants:
        if f"/{VERDICTS}" in text or f"{VERDICTS}/" in text:
            return SHELL_REASON
        if "evals/claude-code" in text and "verd" in text:
            return SHELL_REASON
        if _inside_bench(cwd) and ("verd" in text or any(ch in text for ch in "*?[" + _EXPANSIONS)):
            return SHELL_REASON
    for token in filter(None, _TOKENS.split(command)):
        folded = token.replace("\\", "/").casefold()
        if "claude-code" in folded and any(ch in folded for ch in _EXPANSIONS):
            return SHELL_REASON
        if c.glob_could_match(token, cwd, GLOB_SAMPLES, dotfiles=False):
            return SHELL_REASON
    return None


def agent_reason(tool_input: dict[str, Any]) -> str | None:
    kind = str(tool_input.get("subagent_type") or "").strip().casefold()
    model = tool_input.get("model")
    if kind.rsplit(":", 1)[-1] != JUDGE or model is None or not str(model).strip():
        return None
    return (
        f"{JUDGE} lancé avec model={str(model)[:40]!r} : ce paramètre remplacerait le modèle du "
        "fichier de l'agent (ADR-074, B366) ; relancer sans paramètre model"
    )


def decide(
    tool_name: str, tool_input: dict[str, Any], cwd: str | None, agent: str | None = None
) -> tuple[str, str | None]:
    """Return (target, reason) for a PreToolUse call; reason is None when it is allowed."""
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
        return target, write_reason(tool_name, target, cwd, agent)
    if agent == JUDGE:  # a tool its file does not give it
        return tool_name, f"{tool_name} : {JUDGE_REASON}"
    return tool_name, None


def journal_verdict(hook_input: dict[str, Any], run: str, label: str, text: str) -> str | None:
    """Journal the verdict's digest (R11). Returns an error message on failure."""
    try:
        if str(c.ROOT) not in sys.path:
            sys.path.insert(0, str(c.ROOT))
        from core.audit.chain import AuditJournal, default_journal_path, sha256_ref
        from core.evals.claude_code_journal import journal_verdict as append

        settings = c.ROOT / ".claude" / "settings.json"
        versions = {"config": sha256_ref(settings.read_bytes())} if settings.exists() else {}
        origin = {
            key: str(hook_input.get(key, ""))[:120]
            for key in ("agent_id", "agent_type", "session_id", "tool_use_id")
        }
        journal = AuditJournal(default_journal_path(c.ROOT))
        append(journal, run, label, text, versions=versions, origin=origin)
    except Exception as exc:
        return f"{type(exc).__name__}: {exc}"
    return None


def record(hook_input: dict[str, Any], tool_input: dict[str, Any], cwd: str | None) -> None:
    """PostToolUse: journal a verdict the judge has just written."""
    target = tool_input.get("file_path")
    if str(hook_input.get("tool_name")) != "Write" or acting_agent(hook_input) != JUDGE:
        return
    found = verdict_file(target, cwd) if isinstance(target, str) else None
    if found is None:
        return
    text = Path(c.normalise(str(target), cwd)).read_text(encoding="utf-8")
    error = journal_verdict(hook_input, *found, text)
    if error:
        sys.stderr.write(
            f"Verdict {found[1]} non journalisé ({error}) : la notation le refusera (B366).\n"
        )
        sys.exit(2)


def main() -> None:
    hook_input = c.read_hook_input()
    tool_input = hook_input.get("tool_input")
    if not isinstance(tool_input, dict):
        c.deny(hook_input, str(tool_input), "entrée d'outil illisible : refus par précaution")
    cwd = hook_input.get("cwd") or None
    if hook_input.get("hook_event_name") == "PostToolUse":
        record(hook_input, tool_input, cwd)
        return
    tool_name = str(hook_input.get("tool_name", ""))
    target, reason = decide(tool_name, tool_input, cwd, acting_agent(hook_input))
    if reason:
        c.deny(hook_input, target, reason)


if __name__ == "__main__":
    c.run_fail_closed(main)

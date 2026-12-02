"""Hooks of B360 (ADR-076): regression tests from the second independent review of 02/12/2026.

Each test named « review2 » turns one of the review's probes into a test; each fails on the code
before its fix. The helpers and fixtures are those of ``test_hook_bridge.py``.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from core.audit import AuditJournal
from core.audit.chain import AuditError
from core.verification import user_said as us
from core.verification.trace import tool_output
from tests.conftest import REPO_ROOT
from tests.hooks.hookutil import load_hook, run_hook
from tests.hooks.test_hook_bridge import (
    ANSWER,
    BRIDGE_VERIFY,
    DIGESTER,
    SESSION,
    USAGE,
    c,
    guard_answer,
    guard_bridge,
    hook_main,
    invoke,
    journal,
    keyed_journal,
    payloads,
    prompt,
    record_prompt,
    stop,
    tool_call,
    verified,
    written,
)

pytestmark = pytest.mark.hooks
guard_room = load_hook("guard_room")
__all__ = ["journal", "keyed_journal"]  # fixtures


@pytest.mark.parametrize(
    "gap", ["<!-- -->", "<b></b>", "[](a)", "&zwnj;", "\\", "\u0301", "\x01", "^"]
)
def test_review2_a_draft_split_by_what_renders_as_nothing_is_refused_end_to_end(
    tmp_path: Path,
    keyed_journal: AuditJournal,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    gap: str,
) -> None:
    """Finding 1 (probe F1): the bridge verified « 12<b></b>500 € » as 12 and 500 €, shown 12500 €;
    the Stop gate then let the shown text end the turn."""
    from interfaces.mcp_server.server import Bridge

    session = Bridge(journal=keyed_journal, digester=DIGESTER)
    session.outputs.append(tool_output("c1", "x", {"texte": "12 positions, frais 500 €"}))
    draft = f"Ton PEA vaut 12{gap}500 €."
    call = tool_call(BRIDGE_VERIFY, {"brouillon": draft})
    assert invoke(hook_main(guard_bridge), call, monkeypatch, capsys)[0] == 0
    result = session.verify(draft)
    assert result["ok"] is False and result["illisibles"]
    _code, output, _err = invoke(
        hook_main(guard_answer), stop(tmp_path, draft), monkeypatch, capsys
    )
    assert output["decision"] == "block"


# --- B and H: the transcript the Stop hook reads ------------------------------------------------


def _said(value: str) -> dict[str, Any]:
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": value}]}}


def _tool(n: int) -> list[dict[str, Any]]:
    use = {"type": "tool_use", "id": f"t{n}", "name": "Read", "input": {"file_path": "x"}}
    done = {"type": "tool_result", "tool_use_id": f"t{n}", "content": "ok"}
    return [
        {"type": "assistant", "message": {"content": [use]}},
        {"type": "user", "message": {"role": "user", "content": [done]}},
    ]


def _stop_on(tmp_path: Path, lines: list[dict[str, Any]], last: str) -> dict[str, Any]:
    path = tmp_path / "review2.jsonl"
    prompt = {"type": "user", "message": {"role": "user", "content": "Combien ?"}}
    body = "".join(json.dumps(line) + "\n" for line in [prompt, *lines])
    path.write_text(body, encoding="utf-8")
    return {**stop(tmp_path), "transcript_path": str(path), "last_assistant_message": last}


def test_review2_a_compaction_mid_turn_does_not_hide_a_figure(
    tmp_path: Path, keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """Finding B (probe ``test_auto_compact_mid_turn``): ALLOWED before the fix."""
    compacted = [
        {"type": "system", "subtype": "compact_boundary", "content": "Conversation compacted"},
        {
            "type": "user",
            "isCompactSummary": True,
            "isVisibleInTranscriptOnly": True,
            "message": {"role": "user", "content": "This session is being continued …"},
        },
    ]
    lines = [_said("Tu as 99 999 € de côté."), *_tool(1), *compacted, *_tool(2), _said("Voilà.")]
    payload = _stop_on(tmp_path, lines, "Voilà.")
    _code, output, _err = invoke(hook_main(guard_answer), payload, monkeypatch, capsys)
    assert output["decision"] == "block"


def test_review2_a_transcript_behind_on_an_identical_block_blocks(
    tmp_path: Path, keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """Finding H (probe ``test_lagging_prefix_with_repeated_text``): the turn was « Voilà. »,
    a tool, « 99 999 € », a tool, « Voilà. »; the file stopped after the first tool."""
    payload = _stop_on(tmp_path, [_said("Voilà."), *_tool(1)], "Voilà.")
    _code, output, _err = invoke(hook_main(guard_answer), payload, monkeypatch, capsys)
    assert output["decision"] == "block" and "en retard" in output["reason"]


@pytest.mark.parametrize(
    "shown", ["Comptez XII mois.", "Total : ЗOO euros.", "La moitié de ton capital.", "a dozen"]
)
def test_review2_the_stop_gate_asks_a_check_for_numerals_and_quantity_words(
    tmp_path: Path,
    keyed_journal: AuditJournal,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    shown: str,
) -> None:
    """Rest of finding 5: these ended a turn without any verification."""
    _code, output, _err = invoke(
        hook_main(guard_answer), stop(tmp_path, shown), monkeypatch, capsys
    )
    assert output["decision"] == "block"


# --- D: a Stop hook's failure, and the journal's lock ----------------------------------------


def test_review2_a_stop_hook_crash_blocks_by_json_on_stdout(tmp_path: Path) -> None:
    """Finding D: exit 2 with a blank stdout is non-blocking on Stop when stderr says « No such
    file »; the hook now prints the block and exits 0, as Claude Code runs it."""
    result = run_hook("guard_answer", "pas du json", tmp_path / "j.jsonl")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["decision"] == "block"


def test_review2_a_missing_file_inside_the_stop_hook_still_blocks(
    tmp_path: Path, keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    def missing(_hook_input: Any) -> dict[str, Any]:
        raise FileNotFoundError(2, "No such file or directory", "x")

    monkeypatch.setattr(guard_answer, "respond", missing)
    code, output, err = invoke(hook_main(guard_answer), stop(tmp_path), monkeypatch, capsys)
    assert (code, output["decision"]) == (0, "block")
    assert "No such file" not in err and "FileNotFoundError" in output["reason"]


@contextmanager
def held(lock: Path) -> Iterator[None]:
    """Another process's hold on the journal's lock (flock locks one open file each)."""
    import fcntl

    lock.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock, os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX)
    try:
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def finishes(seconds: float, work: Callable[[], Any]) -> Any:
    """``work``'s result, or a failure if it is still waiting after ``seconds``."""
    done: list[Any] = []
    thread = threading.Thread(target=lambda: done.append(work()), daemon=True)
    thread.start()
    thread.join(seconds)
    assert not thread.is_alive(), "still waiting for the journal's lock"
    return done[0]


posix_only = pytest.mark.skipif(sys.platform == "win32", reason="flock: Linux and macOS")


@posix_only
def test_review2_the_journal_gives_up_a_lock_held_too_long(tmp_path: Path) -> None:
    log = AuditJournal(tmp_path / "journal.jsonl", lock_timeout=0.1)
    with held(log.lock_path):

        def append() -> str:
            with pytest.raises(AuditError, match="verrouillé"):
                log.append(actor="interface", event="DECISION", payload={"x": 1})
            return "refusé"

        assert finishes(5, append) == "refusé"
    log.append(actor="interface", event="DECISION", payload={"x": 1})  # free again


@posix_only
def test_review2_hooks_fail_closed_on_a_lock_held_too_long(
    tmp_path: Path, keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """Finding D: ``flock`` waited forever; past the hook's timeout, Claude Code goes on."""
    monkeypatch.setattr(c, "LOCK_TIMEOUT", 0.1, raising=False)
    verified(keyed_journal)
    with held(keyed_journal.lock_path):
        code, output, _err = finishes(
            5, lambda: invoke(hook_main(guard_answer), stop(tmp_path), monkeypatch, capsys)
        )
        assert (code, output["decision"]) == (0, "block")  # the permit cannot be journaled
        call = tool_call(BRIDGE_VERIFY, {"brouillon": ANSWER})
        code, _output, err = finishes(
            5, lambda: invoke(hook_main(guard_bridge), call, monkeypatch, capsys)
        )
        assert code == 2 and "AuditError" in err
        code, output, _err = finishes(
            5, lambda: invoke(record_prompt.main, prompt(), monkeypatch, capsys)
        )
        assert code == 0 and "non enregistrés" in output["systemMessage"]
    assert not us.session_evidence(keyed_journal, SESSION, DIGESTER).numbers


# --- A, F, G and the room's own hooks: usage/.claude/settings.json ---------------------------

USAGE_SETTINGS = USAGE / ".claude" / "settings.json"


def usage_settings() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(USAGE_SETTINGS.read_text(encoding="utf-8"))
    return data


def test_review2_the_room_reads_inside_its_folder_only() -> None:
    """Finding A: a bare ``Read``, ``Grep`` or ``Glob`` allow « Matches all file reads »
    (permissions reference), ``../infra/.env`` included, while the ``.env`` deny rules were
    anchored under ``usage/``."""
    permissions = usage_settings()["permissions"]
    for rule in permissions["allow"]:
        assert rule.split("(")[0] not in {"Read", "Grep", "Glob", "LSP"}, rule
    assert permissions["blockReadsOutsideWorkingDirectories"] is True
    assert {
        "Read(//**/.env)",
        "Read(//**/.env.*)",
        "Read(//**/secrets/**)",
        "Read(~/.claude/.credentials.json)",
        "Read(~/.config/cerveau/**)",
    } <= set(permissions["deny"])


def test_review2_the_room_denies_the_tools_that_show_text_without_approval() -> None:
    """Finding G: tools that need no permission and display text to the user."""
    denied = set(usage_settings()["permissions"]["deny"])
    shown = {"PushNotification", "SendUserFile", "TaskCreate", "TaskUpdate", "TodoWrite"}
    assert shown | {"EnterPlanMode"} <= denied


def test_review2_the_room_s_hooks_cannot_be_switched_off_from_the_room() -> None:
    """Finding F: hooks reload live; a « disableAllHooks: true » of the user's settings yields to
    the project's false, and a settings change during the session is refused."""
    settings = usage_settings()
    assert settings["disableAllHooks"] is False
    [entry] = settings["hooks"]["ConfigChange"]
    assert set(entry["matcher"].split("|")) == {
        "user_settings",
        "project_settings",
        "local_settings",
    }


@pytest.mark.parametrize(("event", "block"), [("PreCompact", True), ("ConfigChange", True)])
def test_review2_the_room_s_new_hooks_run_the_platform_s_script(event: str, block: bool) -> None:
    [entry] = usage_settings()["hooks"][event]
    [command] = entry["hooks"]
    assert command["command"] == "python" and command.get("onFailure") == "block"
    [arg] = command["args"]
    assert arg == "${CLAUDE_PROJECT_DIR}/../.claude/hooks/guard_room.py"
    assert (USAGE / arg.removeprefix("${CLAUDE_PROJECT_DIR}/")).resolve().is_file()


def test_review2_api_errors_are_journaled_by_the_room() -> None:
    """Finding E: an API error fires ``StopFailure``, not ``Stop``."""
    [entry] = usage_settings()["hooks"]["StopFailure"]
    [command] = entry["hooks"]
    assert command["args"] == ["${CLAUDE_PROJECT_DIR}/../.claude/hooks/guard_room.py"]


def room(hook_input: dict[str, Any]) -> dict[str, Any]:
    return {"session_id": SESSION, "cwd": str(USAGE), **hook_input}


@pytest.mark.parametrize("trigger", ["auto", "manual"])
def test_review2_the_room_refuses_any_compaction(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any, trigger: str
) -> None:
    """Finding B: a compaction's summary takes the place of the turn the Stop hook reads."""
    payload = room({"hook_event_name": "PreCompact", "trigger": trigger})
    code, _output, err = invoke(hook_main(guard_room), payload, monkeypatch, capsys)
    assert code == 2 and "compaction est refusée" in err
    [refusal] = [e for e in payloads(journal) if e["event"] == "POLICY"]
    assert refusal["payload"]["target"] == f"PreCompact:{trigger}"


@pytest.mark.parametrize(
    ("source", "code"),
    [
        ("user_settings", 2),
        ("project_settings", 2),
        ("local_settings", 2),
        (None, 2),
        ("policy_settings", 0),  # cannot be blocked (hooks reference)
        ("skills", 0),
    ],
)
def test_review2_the_room_refuses_a_settings_change(
    journal: AuditJournal,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    source: str | None,
    code: int,
) -> None:
    payload = room({"hook_event_name": "ConfigChange", "source": source})
    assert invoke(hook_main(guard_room), payload, monkeypatch, capsys)[0] == code


def test_review2_an_api_error_is_journaled_and_said_at_the_next_prompt(
    keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    invoke(record_prompt.main, prompt(prompt_id="p1"), monkeypatch, capsys)
    failure = room(
        {
            "hook_event_name": "StopFailure",
            "prompt_id": "p1",
            "error": "rate_limit",
            "error_details": "429 Too Many Requests",
            "last_assistant_message": "API Error: Rate limit reached",
        }
    )
    assert invoke(hook_main(guard_room), failure, monkeypatch, capsys) == (0, {}, "")
    last = us.last_answer(keyed_journal, SESSION, DIGESTER) or {}
    assert (last["decision"], last["raison"], last["prompt_id"]) == (
        "refus",
        "erreur_api:rate_limit",
        "p1",
    )
    assert "Rate limit" not in written(keyed_journal) and "429" not in written(keyed_journal)
    _code, output, _err = invoke(record_prompt.main, prompt(prompt_id="p2"), monkeypatch, capsys)
    assert "sans que ses chiffres soient vérifiés" in output["systemMessage"]


def test_review2_an_interrupted_turn_is_said_at_the_next_prompt(
    tmp_path: Path, keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """Finding E: the warning goes on when the previous prompt has no ``permis`` decision, as the
    docstring said for an interrupt (no Stop hook runs then)."""
    invoke(record_prompt.main, prompt(prompt_id="p1"), monkeypatch, capsys)
    _code, output, _err = invoke(record_prompt.main, prompt(prompt_id="p2"), monkeypatch, capsys)
    assert "sans vérification" in output["hookSpecificOutput"]["additionalContext"]
    assert "interrompue" in output["systemMessage"]
    payload = stop(tmp_path, "Voilà, c'est fait.", prompt_id="p2")
    assert invoke(hook_main(guard_answer), payload, monkeypatch, capsys) == (0, {}, "")
    _code, output, _err = invoke(record_prompt.main, prompt(prompt_id="p3"), monkeypatch, capsys)
    assert "systemMessage" not in output  # p2 ended with a permit


@pytest.mark.parametrize(
    "payload",
    ["pas du json", json.dumps({"hook_event_name": "Autre"}), json.dumps({"session_id": "a b"})],
)
def test_review2_an_unreadable_room_event_fails_closed(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any, payload: str
) -> None:
    assert invoke(hook_main(guard_room), payload, monkeypatch, capsys)[0] == 2


def test_review2_the_room_hook_runs_as_claude_code_runs_it(tmp_path: Path) -> None:
    payload = room({"hook_event_name": "PreCompact", "trigger": "auto"})
    result = run_hook("guard_room", payload, tmp_path / "journal.jsonl")
    assert result.returncode == 2 and "compaction" in result.stderr
    code = "import sys; sys.path[:0] = [sys.argv[1], sys.argv[2]]; import guard_room, record_prompt"
    hooks = str(REPO_ROOT / ".claude" / "hooks")
    isolated = subprocess.run(
        [sys.executable, "-I", "-S", "-c", code, hooks, str(REPO_ROOT)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert isolated.returncode == 0, isolated.stderr

"""Hooks of B360 (ADR-076), in the usage folder: the user's figures journaled from the prompt, the
bridge's handshake, a closed room, and no unverified figure at the end of a turn.

``record_prompt`` (UserPromptSubmit), ``guard_bridge`` (PreToolUse) and ``guard_answer`` (Stop)
are registered in ``usage/.claude/settings.json`` only, where they always act. The tests point them
to a temporary journal and a test key (B362: no test reads a real key). A hook run as a subprocess
is only given inputs it decides on before loading any key.

The regression tests named « review » come from the read-only review of 01/12/2026: each one fails
on the code before its fix.
"""

from __future__ import annotations

import io
import json
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from core.audit import AuditJournal, keyed, verify
from core.audit.chain import AuditError
from core.audit.keyed import AuditKey, Digester
from core.verification import user_said as us
from core.verification.trace import tool_output
from tests.conftest import REPO_ROOT
from tests.hooks.hookutil import load_hook, run_hook

pytestmark = pytest.mark.hooks
c = load_hook("_common")
bridge_hooks = load_hook("_bridge")
record_prompt = load_hook("record_prompt")
guard_bridge = load_hook("guard_bridge")
guard_answer = load_hook("guard_answer")
protect = load_hook("protect_paths")
shell = load_hook("guard_shell")

KEY = AuditKey(bytes(range(32)))  # a test key (B362, conftest)
DIGESTER = Digester(KEY)
FORGER = Digester(AuditKey(bytes(range(1, 33))))  # a key that is not the user's
SESSION = "8d2f3c41-0360-4b60-9a60-000000000360"
OTHER_SESSION = "8d2f3c41-0360-4b60-9a60-0000000000ff"
PROMPT = "J'ai 12 345 € sur mon Livret A et 987 654 € ailleurs depuis le 17 décembre 2024."
ANSWER = "Tes 12 345 € du Livret A restent disponibles."
USAGE = REPO_ROOT / "usage"
_HEX = re.compile(r'[0-9a-f]{16,}|"ts":"[^"]*"')  # digests, hashes, ids and timestamps


class HeldKey:
    """A key store that holds the test key: what ``keyed.default_store`` gives the hooks here."""

    def __init__(self, key: AuditKey) -> None:
        self.key = key

    def exists(self) -> bool:
        return True

    def load(self) -> AuditKey:
        return self.key

    def save(self, key: AuditKey) -> None:  # pragma: no cover - never called
        raise AssertionError("no test writes a key")


@pytest.fixture
def journal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AuditJournal:
    """A temporary journal, no key yet."""
    path = tmp_path / "audit" / "journal.jsonl"
    monkeypatch.setenv("CERVEAU_AUDIT_JOURNAL", str(path))
    return AuditJournal(path)


@pytest.fixture
def keyed_journal(journal: AuditJournal, monkeypatch: pytest.MonkeyPatch) -> AuditJournal:
    """The same, with the test key enrolled as the user does (ADR-077)."""
    monkeypatch.setattr(keyed, "default_store", lambda: HeldKey(KEY))
    keyed.record_enrolment(journal, KEY, rotated=False)
    return journal


def invoke(
    main: Callable[[], None], payload: Any, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> tuple[int, dict[str, Any], str]:
    """Run a hook's main in-process as Claude Code would: JSON on stdin, exit code, stdout."""
    raw = payload if isinstance(payload, str) else json.dumps(payload)
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw.encode("utf-8"))))
    with pytest.raises(SystemExit) as stopped:
        main()
    out = capsys.readouterr()
    code = stopped.value.code
    return int(code or 0), json.loads(out.out) if out.out.strip() else {}, out.err


def hook_main(module: ModuleType) -> Callable[[], None]:
    if module is record_prompt:
        return module.main
    runner = c.run_fail_closed
    if module is guard_answer:  # its own runner: a crash blocks by JSON, exit 0 (review 2)
        runner = getattr(module, "run", runner)
    return lambda: runner(module.main)


def prompt(
    session: str = SESSION, text: str = PROMPT, prompt_id: str | None = "p1", **extra: Any
) -> dict[str, Any]:
    payload = {
        "hook_event_name": "UserPromptSubmit",
        "session_id": session,
        "prompt": text,
        "cwd": str(USAGE),
    } | extra
    if prompt_id is not None:
        payload["prompt_id"] = prompt_id
    return payload


def tool_call(
    tool_name: str,
    tool_input: dict[str, Any] | None = None,
    *,
    session: str = SESSION,
    prompt_id: str | None = "p1",
    source: str | None = "project",
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "hook_event_name": "PreToolUse",
        "session_id": session,
        "tool_name": tool_name,
        "tool_input": tool_input or {},
        "tool_use_id": "toolu_b360",
    }
    if prompt_id is not None:
        payload["prompt_id"] = prompt_id
    if source is not None:
        payload["mcp_server"] = {"name": "cerveau-plateforme", "source": source}
    return payload


def transcript(tmp_path: Path, *texts: str, question: str = "Combien ?") -> str:
    """A transcript in the format ``turn_text`` reads: a prompt, then Claude's text blocks, each
    followed by a tool call and its result but the last."""
    lines = [
        {"type": "user", "isSidechain": False, "message": {"role": "user", "content": "Avant ?"}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "Avant : 1 €."}]}},
        {"type": "user", "isSidechain": False, "message": {"role": "user", "content": question}},
    ]
    for n, value in enumerate(texts):
        lines.append(
            {"type": "assistant", "message": {"content": [{"type": "text", "text": value}]}}
        )
        if n < len(texts) - 1:
            use = {"type": "tool_use", "id": f"t{n}", "name": "x", "input": {}}
            done = {"type": "tool_result", "tool_use_id": f"t{n}", "content": "ok"}
            lines.append({"type": "assistant", "message": {"content": [use]}})
            lines.append({"type": "user", "message": {"role": "user", "content": [done]}})
    path = tmp_path / f"transcript-{len(list(tmp_path.glob('transcript-*')))}.jsonl"
    path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    return str(path)


def stop(
    tmp_path: Path,
    *texts: str,
    session: str = SESSION,
    prompt_id: str | None = "p1",
    **extra: Any,
) -> dict[str, Any]:
    texts = texts or (ANSWER,)
    payload: dict[str, Any] = {
        "hook_event_name": "Stop",
        "session_id": session,
        "stop_hook_active": False,
        "transcript_path": transcript(tmp_path, *texts),
        "last_assistant_message": texts[-1],
        "background_tasks": [],
        "session_crons": [],
    } | extra
    if prompt_id is not None:
        payload["prompt_id"] = prompt_id
    return payload


def payloads(journal: AuditJournal) -> list[dict[str, Any]]:
    if not journal.path.exists():
        return []
    found = []
    for line in journal.path.read_text(encoding="utf-8").splitlines():
        entry = json.loads(line)
        payload = journal.read_payload(entry["payload_ref"]) if entry["payload_ref"] else {}
        found.append({**entry, "payload": payload})
    return found


def kinds(journal: AuditJournal) -> list[str]:
    return [str(e["payload"].get("type", e["event"])) for e in payloads(journal)]


def written(journal: AuditJournal) -> str:
    """The journal and its payloads, without the hex runs of digests and hashes."""
    texts = [journal.path.read_text(encoding="utf-8")] if journal.path.exists() else []
    if journal.payload_dir.exists():
        texts += [p.read_text(encoding="utf-8") for p in sorted(journal.payload_dir.iterdir())]
    return _HEX.sub("", "\n".join(texts))


BRIDGE_VERIFY = "mcp__cerveau-plateforme__verifier"
VERIFY_UNDERSCORE = "mcp__cerveau_plateforme__verifier"


# --- record_prompt ------------------------------------------------------------------------------


def test_a_prompt_is_journaled_by_sealed_digests_and_no_digit_string(
    keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    code, output, err = invoke(record_prompt.main, prompt(), monkeypatch, capsys)
    assert (code, err) == (0, "") and "systemMessage" not in output
    assert "`verifier`" in output["hookSpecificOutput"]["additionalContext"]  # every prompt
    [message] = [e for e in payloads(keyed_journal) if e["request_id"].startswith("cc-message:")]
    assert message["payload"]["comptes"] == {"nombres": 2, "dates": 1, "empreintes": 3}
    assert us.sealed(DIGESTER, message["payload"])
    text = written(keyed_journal)
    for digits in re.findall(r"\d+(?:[  ]\d+)*", PROMPT):  # 12 345, 987 654, 17, 2024
        for form in {digits, re.sub(r"\D", "", digits), *re.findall(r"\d{3,}", digits)}:
            assert len(form) < 3 or form not in text, form
    assert '"17"' not in text and ":17," not in text
    for word in ("Livret", "ailleurs", "décembre"):
        assert word not in text
    said = us.session_evidence(keyed_journal, SESSION, DIGESTER)
    assert said.number(us.extract_numbers("tes 987 654 €")[0])
    assert verify(keyed_journal.path).ok


@pytest.mark.parametrize("origin", ["poll_event", "task_notification", ""])
def test_review_a_turn_that_is_no_user_prompt_is_never_recorded_as_the_user_s(
    keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any, origin: str
) -> None:
    """Review, finding 3: Code Mode output reached UserPromptSubmit before v2.1.328."""
    payload = prompt(text="Sortie du code : J'ai 77 777 € sur mon PEA", source=origin)
    assert invoke(record_prompt.main, payload, monkeypatch, capsys) == (0, {}, "")
    assert kinds(keyed_journal)[-1] == "tour_non_utilisateur"
    assert not us.session_evidence(keyed_journal, SESSION, DIGESTER).numbers
    assert "77" not in written(keyed_journal)


def test_review_a_prompt_without_prompt_id_is_not_recorded(
    keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """Review, finding 6: a missing prompt_id is never written as ``""``."""
    _code, output, _err = invoke(record_prompt.main, prompt(prompt_id=None), monkeypatch, capsys)
    assert "prompt_id" in output["systemMessage"] or "ValueError" in output["systemMessage"]
    assert "message_utilisateur" not in kinds(keyed_journal)


def test_without_the_key_the_prompt_goes_through_with_a_warning(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    code, output, _err = invoke(record_prompt.main, prompt(), monkeypatch, capsys)
    assert code == 0 and "decision" not in output
    assert "non enregistrés" in output["systemMessage"]
    assert "tests : aucune clé" in output["systemMessage"]  # conftest's refusal, said as is
    assert not re.search(r"\d", output["systemMessage"].replace("B360", ""))
    assert "cc-message" not in (journal.path.read_text("utf-8") if journal.path.exists() else "")


@pytest.mark.parametrize(
    "payload",
    ["pas du json", "[1]", json.dumps({"session_id": "a b", "prompt": "1 €"}), json.dumps({})],
)
def test_an_unreadable_prompt_goes_through_with_a_warning(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any, payload: str
) -> None:
    code, output, _err = invoke(record_prompt.main, payload, monkeypatch, capsys)
    assert code == 0 and "non enregistrés" in output["systemMessage"]


def test_a_prompt_without_text_goes_through_with_a_warning(
    keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    payload = {k: v for k, v in prompt().items() if k != "prompt"}
    _code, output, _err = invoke(record_prompt.main, payload, monkeypatch, capsys)
    assert "ValueError" in output["systemMessage"]


def test_an_unwritable_journal_lets_the_prompt_through_with_a_warning(
    tmp_path: Path, keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    blocker = tmp_path / "fichier"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setenv("CERVEAU_AUDIT_JOURNAL", str(blocker / "journal.jsonl"))
    code, output, _err = invoke(record_prompt.main, prompt(), monkeypatch, capsys)
    assert code == 0 and "non enregistrés" in output["systemMessage"]
    code, output, _err = invoke(record_prompt.main, prompt(source="poll"), monkeypatch, capsys)
    assert code == 0 and "non enregistrés" in output["systemMessage"]


def test_a_crash_lets_the_prompt_through_with_a_warning(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    def broken(_hook_input: Any) -> dict[str, Any]:
        raise RuntimeError("panne")

    monkeypatch.setattr(record_prompt, "respond", broken)
    code, output, _err = invoke(record_prompt.main, prompt(), monkeypatch, capsys)
    assert code == 0 and "RuntimeError" in output["systemMessage"]


def test_a_session_is_told_of_its_unverified_turn(
    tmp_path: Path, keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    _code, output, _err = invoke(record_prompt.main, prompt(), monkeypatch, capsys)
    assert "sans vérification" not in output["hookSpecificOutput"]["additionalContext"]
    invoke(hook_main(guard_answer), stop(tmp_path, "Tu as 5 €."), monkeypatch, capsys)  # blocked
    _code, output, _err = invoke(record_prompt.main, prompt(), monkeypatch, capsys)
    assert "sans vérification" in output["hookSpecificOutput"]["additionalContext"]
    assert "sans que ses chiffres soient vérifiés" in output["systemMessage"]
    _code, output, _err = invoke(record_prompt.main, prompt(OTHER_SESSION), monkeypatch, capsys)
    assert "systemMessage" not in output  # another session: nothing of this one


def test_an_unreadable_journal_after_recording_is_said(
    keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    def unreadable(*_args: Any) -> None:
        raise AuditError("journal illisible")

    monkeypatch.setattr(us, "unanswered", unreadable)
    _code, output, _err = invoke(record_prompt.main, prompt(), monkeypatch, capsys)
    assert "journal illisible" in output["systemMessage"]


# --- guard_bridge -------------------------------------------------------------------------------


@pytest.mark.parametrize("tool", [BRIDGE_VERIFY, VERIFY_UNDERSCORE])
def test_a_verifier_call_journals_its_sealed_handshake(
    keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any, tool: str
) -> None:
    payload = tool_call(tool, {"brouillon": ANSWER}, prompt_id="p7")
    assert invoke(hook_main(guard_bridge), payload, monkeypatch, capsys) == (0, {}, "")
    found = us.find_handshake(keyed_journal, DIGESTER, "  " + ANSWER.replace(" ", "\n"))
    assert found is not None
    assert (found.session_id, found.prompt_id, found.tool_use_id) == (SESSION, "p7", "toolu_b360")
    assert "12345" not in written(keyed_journal) and "Livret" not in written(keyed_journal)
    other = tool_call("mcp__cerveau-plateforme__domaines")
    assert invoke(hook_main(guard_bridge), other, monkeypatch, capsys) == (0, {}, "")


@pytest.mark.parametrize("source", [None, "user", "plugin", "local"])
def test_a_bridge_tool_from_another_source_is_refused(
    keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any, source: str | None
) -> None:
    payload = tool_call(BRIDGE_VERIFY, {"brouillon": ANSWER}, source=source)
    code, _output, err = invoke(hook_main(guard_bridge), payload, monkeypatch, capsys)
    assert code == 2 and "autre source" in err
    assert kinds(keyed_journal)[-1] == "POLICY"


def test_a_handshake_that_cannot_be_written_refuses_the_call(
    tmp_path: Path, keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    blocker = tmp_path / "fichier"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setenv("CERVEAU_AUDIT_JOURNAL", str(blocker / "journal.jsonl"))
    payload = tool_call(BRIDGE_VERIFY, {"brouillon": ANSWER})
    code, _output, err = invoke(hook_main(guard_bridge), payload, monkeypatch, capsys)
    assert code == 2 and "impossible avant l'appel" in err


@pytest.mark.parametrize(
    ("tool_input", "prompt_id"),
    [({}, "p1"), ({"brouillon": 3}, "p1"), ({"brouillon": ANSWER}, None)],
)
def test_review_a_verifier_call_without_its_draft_or_prompt_id_is_refused(
    keyed_journal: AuditJournal,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    tool_input: dict[str, Any],
    prompt_id: str | None,
) -> None:
    """Review, finding 6 (prompt_id): refused, never journaled with ``""``."""
    payload = tool_call(BRIDGE_VERIFY, tool_input, prompt_id=prompt_id)
    assert invoke(hook_main(guard_bridge), payload, monkeypatch, capsys)[0] == 2
    assert "verification_demandee" not in kinds(keyed_journal)


def test_a_verifier_call_without_the_key_is_refused(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    payload = tool_call(BRIDGE_VERIFY, {"brouillon": ANSWER})
    code, _output, err = invoke(hook_main(guard_bridge), payload, monkeypatch, capsys)
    assert code == 2 and "AuditKeyError" in err


SELF_STARTING = [
    ("CronCreate", {"cron": "0 * * * *", "prompt": "relance"}),
    ("ScheduleWakeup", {"delaySeconds": 60}),
    ("SendMessage", {"to": "x", "message": "y"}),
    ("Agent", {"prompt": "x", "description": "x", "subagent_type": "general-purpose"}),
    ("Agent", {"prompt": "x", "description": "x", "name": "teammate-1"}),
    ("Agent", {"prompt": "x", "run_in_background": 0}),
    ("Task", {"prompt": "x"}),
    ("Monitor", {"command": "tail -f x"}),
    ("Workflow", {"script": "x"}),
    ("RemoteTrigger", {"action": "create"}),
    ("Bash", {"command": "sleep 1", "run_in_background": True}),
    ("Bash", {"command": "sleep 1", "run_in_background": "false"}),
    ("PowerShell", {"command": "x", "run_in_background": 1}),
    ("mcp__claude-code-remote__send_later", {"message": "x"}),
    ("mcp__claude-code-remote__create_trigger", {"prompt": "x"}),
    ("mcp__claude-code-remote__update_trigger", {"prompt": "x"}),
    ("mcp__claude-code-remote__fire_trigger", {"trigger_id": "t"}),
    ("mcp__claude-code-remote__send_message", {"message": "x"}),
    ("mcp__x__sendMessage", {}),
    ("mcp__x__send-message", {}),
    ("mcp__x__schedule_message", {}),
    ("mcp__x__create_session", {"prompt": "x"}),
    ("mcp__ccd_session__start_session", {"prompt": "x"}),
    ("mcp__ccd_session__hand_off_to_session", {}),
    ("mcp__x__watch_url", {}),
    ("mcp__ccd_pr__set_monitor", {}),
]


@pytest.mark.parametrize(("tool", "tool_input"), SELF_STARTING, ids=[t for t, _ in SELF_STARTING])
def test_review_a_tool_that_starts_a_turn_is_always_refused(
    journal: AuditJournal,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    tool: str,
    tool_input: dict[str, Any],
) -> None:
    """Review, decision A: in the usage folder, from the first turn (no key needed)."""
    payload = tool_call(tool, tool_input, source=None)
    code, _output, err = invoke(hook_main(guard_bridge), payload, monkeypatch, capsys)
    assert code == 2 and "démarrer un tour" in err
    [refusal] = [e for e in payloads(journal) if e["event"] == "POLICY"]
    assert refusal["payload"]["tool_name"] == tool
    assert refusal["payload"]["session_id"] == SESSION


@pytest.mark.parametrize("tool", ["mcp__ccd_session__mark_chapter", "mcp__memoire__rappel"])
def test_any_other_mcp_tool_is_refused_in_the_room(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any, tool: str
) -> None:
    code, _output, err = invoke(hook_main(guard_bridge), tool_call(tool), monkeypatch, capsys)
    assert code == 2 and "seul le serveur cerveau-plateforme" in err


@pytest.mark.parametrize(
    ("tool", "tool_input"),
    [
        ("Read", {"file_path": "x"}),
        ("Grep", {"pattern": "x"}),
        ("Bash", {"command": "ls"}),
        ("Bash", {"command": "ls", "run_in_background": False}),
    ],
)
def test_other_tools_are_left_to_the_permissions(
    journal: AuditJournal,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    tool: str,
    tool_input: dict[str, Any],
) -> None:
    payload = tool_call(tool, tool_input, source=None)
    assert invoke(hook_main(guard_bridge), payload, monkeypatch, capsys) == (0, {}, "")


def test_a_shell_call_without_readable_input_counts_as_background(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    payload = {**tool_call("Bash", source=None), "tool_input": "x"}
    assert invoke(hook_main(guard_bridge), payload, monkeypatch, capsys)[0] == 2


@pytest.mark.parametrize("stdin", ["pas du json", "[1]", json.dumps({"tool_input": {}})])
def test_an_unreadable_tool_call_fails_closed(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any, stdin: str
) -> None:
    assert invoke(hook_main(guard_bridge), stdin, monkeypatch, capsys)[0] == 2


# --- guard_answer -------------------------------------------------------------------------------


def verified(
    journal: AuditJournal,
    text: str = ANSWER,
    *,
    ok: bool = True,
    session: str = SESSION,
    prompt_id: str = "p1",
    digester: Digester = DIGESTER,
) -> None:
    """A verification as the bridge journals it, sealed with ``digester``."""
    handshake = us.Handshake("h", session, prompt_id, "toolu_b360", us.draft_digest(DIGESTER, text))
    us.record_verification(journal, digester, handshake, {}, ok=ok, source="cerveau-plateforme")


def test_a_verified_turn_ends(
    tmp_path: Path, keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    verified(keyed_journal)
    assert invoke(hook_main(guard_answer), stop(tmp_path), monkeypatch, capsys) == (0, {}, "")
    spaced = stop(tmp_path, "  Tes 12 345 €\n du Livret A\trestent disponibles. ")
    assert invoke(hook_main(guard_answer), spaced, monkeypatch, capsys) == (0, {}, "")
    last = us.last_answer(keyed_journal, SESSION, DIGESTER) or {}
    assert (last["decision"], last["raison"]) == ("permis", "verifiee")
    assert us.draft_matches(DIGESTER, ANSWER, last["brouillon"])


@pytest.mark.parametrize(
    "case",
    ["aucune", "ok faux", "autre texte", "autre message", "autre session", "sans la clé"],
)
def test_an_unverified_turn_is_blocked_and_journaled(
    tmp_path: Path,
    keyed_journal: AuditJournal,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    case: str,
) -> None:
    if case == "ok faux":
        verified(keyed_journal, ok=False)
    elif case == "autre texte":
        verified(keyed_journal, "Tes 12 345 € du Livret B restent disponibles.")
    elif case == "autre message":
        verified(keyed_journal, prompt_id="p0")
    elif case == "autre session":
        verified(keyed_journal, session=OTHER_SESSION)
    elif case == "sans la clé":
        verified(keyed_journal, digester=FORGER)
    code, output, _err = invoke(hook_main(guard_answer), stop(tmp_path), monkeypatch, capsys)
    assert code == 0 and output["decision"] == "block"
    assert "`verifier`" in output["reason"] and "exactement" in output["reason"]
    assert "pas vérifiés" in output["systemMessage"]
    for text in (output["reason"], output["systemMessage"]):
        assert not re.search(r"\d", text.replace("B360", "").replace("R1", ""))
    last = us.last_answer(keyed_journal, SESSION, DIGESTER) or {}
    assert last["decision"] == "refus" and last["digest_key_id"] == DIGESTER.key_id
    assert us.draft_matches(DIGESTER, ANSWER, last["brouillon"])
    assert "12345" not in written(keyed_journal) and "Livret" not in written(keyed_journal)


def test_review_a_verification_forged_without_the_key_does_not_end_the_turn(
    tmp_path: Path, keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """Review, finding 4: the review's probe copied a handshake's digest into a hand-written
    ``ok`` entry, with the journal API only."""
    answer = "Tu as 99 999 € de côté."
    invoke(
        hook_main(guard_bridge),
        tool_call(BRIDGE_VERIFY, {"brouillon": answer}),
        monkeypatch,
        capsys,
    )
    [handshake] = us.entries(
        keyed_journal, f"{us.REQUEST_PREFIX}{SESSION}:", actor="interface", event="DECISION"
    )
    keyed_journal.append(
        actor="interface",
        event="DECISION",
        request_id=f"{us.VERIFIED_PREFIX}{SESSION}:forged",
        payload={
            "type": "verification",
            "session_id": SESSION,
            "prompt_id": "p1",
            "brouillon": handshake["brouillon"],
            "verification": {"ok": True},
            "sceau": handshake["sceau"],
        },
    )
    _code, output, _err = invoke(
        hook_main(guard_answer), stop(tmp_path, answer), monkeypatch, capsys
    )
    assert output["decision"] == "block"


def test_review_figures_written_before_the_last_block_are_checked(
    tmp_path: Path, keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """Review, decision B: a figure shown before a tool call, then a figure-free last block."""
    payload = stop(tmp_path, "Tu as 99 999 € de côté.", "Voilà, c'est fait.")
    _code, output, _err = invoke(hook_main(guard_answer), payload, monkeypatch, capsys)
    assert output["decision"] == "block"
    verified(keyed_journal, "Tu as 99 999 € de côté.\nVoilà, c'est fait.")
    assert invoke(hook_main(guard_answer), payload, monkeypatch, capsys) == (0, {}, "")


@pytest.mark.parametrize(
    "shown",
    [
        "Loyer:850€",
        "Tu touches 2500/mois",
        "Total : ③⓪⓪ €",
        "Ⅻ mois",
        "soit EUR25000",
        "trois cents",
    ],
)
def test_review_a_figure_the_number_reader_skips_still_needs_a_check(
    tmp_path: Path,
    keyed_journal: AuditJournal,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    shown: str,
) -> None:
    """Review, finding 2: ``has_figures`` let these end a turn."""
    _code, output, _err = invoke(
        hook_main(guard_answer), stop(tmp_path, shown), monkeypatch, capsys
    )
    assert output["decision"] == "block"


def test_review_a_turn_without_prompt_id_is_blocked(
    tmp_path: Path, keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """Review, finding 6: no comparison with an empty prompt_id."""
    verified(keyed_journal, prompt_id="p1")
    payload = stop(tmp_path, prompt_id=None)
    _code, output, _err = invoke(hook_main(guard_answer), payload, monkeypatch, capsys)
    assert output["decision"] == "block" and "prompt_id" in output["reason"]


@pytest.mark.parametrize(
    "pending",
    [{"background_tasks": [{"id": "b1"}]}, {"session_crons": [{"id": "c1"}]}],
)
def test_review_pending_background_work_blocks(
    tmp_path: Path,
    keyed_journal: AuditJournal,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    pending: dict[str, Any],
) -> None:
    """Review, decision A: a background task or a cron would start a turn of its own."""
    verified(keyed_journal)
    payload = stop(tmp_path, **pending)
    _code, output, _err = invoke(hook_main(guard_answer), payload, monkeypatch, capsys)
    assert output["decision"] == "block" and "arrière-plan" in output["reason"]


@pytest.mark.parametrize("broken", ["absent", "en retard"])
def test_a_transcript_that_cannot_tell_the_turn_blocks(
    tmp_path: Path,
    keyed_journal: AuditJournal,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    broken: str,
) -> None:
    verified(keyed_journal)
    payload = stop(tmp_path)
    if broken == "absent":
        payload["transcript_path"] = str(tmp_path / "absent.jsonl")
    else:
        payload["last_assistant_message"] = "Un texte que le transcript n'a pas encore."
    _code, output, _err = invoke(hook_main(guard_answer), payload, monkeypatch, capsys)
    assert output["decision"] == "block" and "texte du tour illisible" in output["reason"]


def test_each_block_is_journaled_for_the_continuation_cap(
    tmp_path: Path, keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    for _ in range(8):
        payload = {**stop(tmp_path), "stop_hook_active": True}
        assert invoke(hook_main(guard_answer), payload, monkeypatch, capsys)[1]["decision"]
    refusals = [e for e in payloads(keyed_journal) if e["payload"].get("decision") == "refus"]
    assert len(refusals) == 8 and all(e["payload"]["stop_hook_active"] for e in refusals)
    assert verify(keyed_journal.path).ok


@pytest.mark.parametrize(
    "answer", ["Voilà, c'est fait.", "C'est un bon choix pour une fois, voir la source [1]."]
)
def test_a_turn_without_figures_ends(
    tmp_path: Path,
    keyed_journal: AuditJournal,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    answer: str,
) -> None:
    payload = stop(tmp_path, answer)
    if "[1]" in answer:  # a digit, even in a citation marker, asks for a check
        assert invoke(hook_main(guard_answer), payload, monkeypatch, capsys)[1]["decision"]
        return
    assert invoke(hook_main(guard_answer), payload, monkeypatch, capsys) == (0, {}, "")
    last = payloads(keyed_journal)[-1]["payload"]
    assert (last["decision"], last["raison"]) == ("permis", "sans_chiffre")
    assert us.last_answer(keyed_journal, SESSION, DIGESTER) is None  # unsealed: no proof


def test_an_unreadable_journal_blocks(
    tmp_path: Path, keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    with keyed_journal.path.open("a", encoding="utf-8") as handle:
        handle.write('{"request_id":"' + us.VERIFIED_PREFIX + SESSION + ':x", cassé}\n')
    code, output, _err = invoke(hook_main(guard_answer), stop(tmp_path), monkeypatch, capsys)
    assert code == 0 and output["decision"] == "block"
    assert "journal illisible" in output["reason"]


def test_a_missing_key_blocks(
    tmp_path: Path, journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    code, output, _err = invoke(hook_main(guard_answer), stop(tmp_path), monkeypatch, capsys)
    assert code == 0 and output["decision"] == "block" and "clé" in output["reason"]
    last = us.last_answer(journal, SESSION, None) or {}
    assert last["decision"] == "refus" and last["brouillon"] is None


def test_a_refusal_the_journal_cannot_keep_is_said(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    blocker = tmp_path / "fichier"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setenv("CERVEAU_AUDIT_JOURNAL", str(blocker / "journal.jsonl"))
    payload = stop(tmp_path, prompt_id=None)
    _code, output, _err = invoke(hook_main(guard_answer), payload, monkeypatch, capsys)
    assert output["decision"] == "block" and "non journalisé" in output["systemMessage"]


@pytest.mark.parametrize("stdin", ["pas du json", json.dumps({"session_id": "a b"})])
def test_an_unreadable_stop_input_fails_closed(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any, stdin: str
) -> None:
    """Fail-closed: a block printed as JSON, exit 0 (second review, finding D)."""
    code, output, _err = invoke(hook_main(guard_answer), stdin, monkeypatch, capsys)
    assert code == 0 and output["decision"] == "block"
    assert "contrôle impossible" in output["reason"]


def test_the_whole_turn_through_the_hooks_and_the_bridge(
    tmp_path: Path, keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """The user's message, the handshake, the bridge's verification, then the end of the turn."""
    from interfaces.mcp_server.server import Bridge

    invoke(record_prompt.main, prompt(prompt_id="p9"), monkeypatch, capsys)
    before, final = "Je regarde ton Livret.", ANSWER
    whole = f"{before}\n{final}"
    call = tool_call(BRIDGE_VERIFY, {"brouillon": whole}, prompt_id="p9")
    assert invoke(hook_main(guard_bridge), call, monkeypatch, capsys)[0] == 0
    result = Bridge(journal=keyed_journal, digester=DIGESTER).verify(whole)
    assert result["ok"] is True and result["utilisateur"][0]["valeur"] == "12 345 €"
    payload = stop(tmp_path, before, final, prompt_id="p9")
    assert invoke(hook_main(guard_answer), payload, monkeypatch, capsys) == (0, {}, "")
    other = stop(tmp_path, before, "Tes 12 345 € et 3 € de plus.", prompt_id="p9")
    assert invoke(hook_main(guard_answer), other, monkeypatch, capsys)[1]["decision"] == "block"
    assert verify(keyed_journal.path).ok


def test_review_a_draft_split_by_a_line_break_is_not_shown_as_verified(
    tmp_path: Path, keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """Review, finding 1 (the review's end-to-end probe)."""
    from interfaces.mcp_server.server import Bridge

    session = Bridge(journal=keyed_journal, digester=DIGESTER)
    session.outputs.append(tool_output("c1", "x", {"texte": "12 positions, frais 500 €"}))
    draft, shown = "Ton PEA vaut 12\n500 €.", "Ton PEA vaut 12 500 €."
    invoke(
        hook_main(guard_bridge), tool_call(BRIDGE_VERIFY, {"brouillon": draft}), monkeypatch, capsys
    )
    assert session.verify(draft)["ok"] is False
    _code, output, _err = invoke(
        hook_main(guard_answer), stop(tmp_path, shown), monkeypatch, capsys
    )
    assert output["decision"] == "block"


# --- as Claude Code runs them, and their settings ----------------------------------------------


@pytest.mark.parametrize(
    ("name", "payload", "code"),
    [
        ("guard_bridge", {"session_id": SESSION, "tool_name": "Read", "tool_input": {}}, 0),
        ("guard_bridge", {"session_id": SESSION, "tool_name": "Agent", "tool_input": {}}, 2),
        ("record_prompt", prompt(source="poll_event"), 0),
    ],
)
def test_the_hooks_run_as_claude_code_runs_them(
    tmp_path: Path, name: str, payload: dict[str, Any], code: int
) -> None:
    """Inputs decided before any key is loaded: no test reads a real key."""
    journal = tmp_path / "journal.jsonl"
    result = run_hook(name, payload, journal)
    assert result.returncode == code, result.stderr
    assert result.stdout == ""


def test_the_stop_hook_runs_as_claude_code_runs_it(tmp_path: Path) -> None:
    result = run_hook("guard_answer", stop(tmp_path, prompt_id=None), tmp_path / "j.jsonl")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["decision"] == "block"


def _settings(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _commands(entry: dict[str, Any]) -> list[str]:
    return [Path(h["args"][0]).name for h in entry["hooks"]]


def test_review_development_sessions_never_run_the_b360_hooks() -> None:
    """Decision A: the platform's own settings keep their four guards and nothing of B360."""
    for path in (
        REPO_ROOT / ".claude" / "settings.json",
        REPO_ROOT.parent / ".claude" / "settings.json",
    ):
        text = path.read_text(encoding="utf-8")
        for name in ("record_prompt", "guard_bridge", "guard_answer"):
            assert name not in text, path
    hooks = _settings(REPO_ROOT / ".claude" / "settings.json")["hooks"]
    assert [_commands(e) for e in hooks["PreToolUse"]] == [
        ["protect_paths.py"],
        ["guard_shell.py"],
        ["guard_mcp.py"],
        ["guard_verdicts.py"],
    ]
    assert set(hooks) == {"PreToolUse", "PostToolUse"}


def test_the_usage_folder_is_a_closed_room() -> None:
    settings = _settings(USAGE / ".claude" / "settings.json")
    assert settings["crossSessionInbound"] == "refuse"
    permissions = settings["permissions"]
    assert permissions["defaultMode"] == "dontAsk"
    assert permissions["disableBypassPermissionsMode"] == "disable"
    assert sorted(permissions["allow"]) == sorted(
        ["mcp__cerveau-plateforme__*", "mcp__cerveau_plateforme__*"]
    )  # second review, finding A: no bare Read, Grep or Glob (they reach the whole disk)
    denied = set(permissions["deny"])
    assert {
        "Bash", "PowerShell", "Edit", "Write", "NotebookEdit", "Agent", "Task", "SendMessage",
        "ListAgents", "CronCreate", "ScheduleWakeup", "Monitor", "Workflow", "RemoteTrigger",
    } <= denied  # fmt: skip
    assert "Read(~/.config/cerveau/**)" in denied and "Edit(~/.config/cerveau/**)" in denied
    assert json.loads((USAGE / ".mcp.json").read_text(encoding="utf-8")) == {"mcpServers": {}}
    assert json.loads((REPO_ROOT / ".mcp.json").read_text(encoding="utf-8")) == {"mcpServers": {}}


def test_the_usage_folder_runs_the_b360_hooks_and_the_guards() -> None:
    hooks = _settings(USAGE / ".claude" / "settings.json")["hooks"]
    assert [_commands(e) for e in hooks["PreToolUse"]] == [
        ["protect_paths.py"],
        ["guard_shell.py"],
        ["guard_bridge.py"],
    ]
    for entry in hooks["PreToolUse"]:
        [command] = entry["hooks"]
        assert command["command"] == "python" and command["onFailure"] == "block"
    [[prompt_hook]] = [e["hooks"] for e in hooks["UserPromptSubmit"]]
    # decision C (02/12/2026): the prompt is blocked if the hook cannot run or times out; the
    # script itself still lets it through, with a warning, on its own errors (ADR-076)
    assert prompt_hook["onFailure"] == "block"
    [[stop_hook]] = [e["hooks"] for e in hooks["Stop"]]
    for entry in [*hooks["PreToolUse"], *hooks["UserPromptSubmit"], *hooks["Stop"]]:
        [command] = entry["hooks"]
        [arg] = command["args"]
        assert arg.startswith("${CLAUDE_PROJECT_DIR}/../.claude/hooks/")
        resolved = USAGE / arg.removeprefix("${CLAUDE_PROJECT_DIR}/")
        assert resolved.resolve().is_file(), arg  # the platform's own scripts
    assert stop_hook["args"] == ["${CLAUDE_PROJECT_DIR}/../.claude/hooks/guard_answer.py"]
    [bridge] = [e for e in hooks["PreToolUse"] if _commands(e) == ["guard_bridge.py"]]
    pattern = re.compile(bridge["matcher"])
    for name in [
        "mcp__cerveau-plateforme__verifier", "mcp__x__send_later", "CronCreate", "ScheduleWakeup",
        "Agent", "Task", "SendMessage", "Monitor", "Workflow", "RemoteTrigger", "Bash",
        "PowerShell",
    ]:  # fmt: skip
        assert pattern.search(name), name
    for name in ["Read", "Write", "TaskCreate", "AgentX", "Grep"]:
        assert not pattern.search(name), name


@pytest.mark.parametrize("target", [".mcp.json", "usage/.mcp.json", "/tmp/autre/.mcp.json"])
def test_any_mcp_json_is_write_protected(target: str) -> None:
    """Decision A: only the user declares an MCP server, by hand."""
    _, reason = protect.decide({"file_path": target}, str(REPO_ROOT), "Edit")
    assert reason and "MCP" in reason
    cwd = c.root_norm()
    for command in (
        f"echo '{{}}' > {target}",
        f"cp autre.json {target}",
        f"sed -i s/a/b/ {target}",
    ):
        assert shell.analyse(command, False, cwd), command


def test_the_hooks_import_under_isolated_mode_without_site() -> None:
    """Claude Code runs them with whatever `python` it finds, before the virtualenv exists."""
    code = (
        "import sys; sys.path[:0] = [sys.argv[1], sys.argv[2]]; "
        "import record_prompt, guard_bridge, guard_answer, _bridge; "
        "from core.verification import user_said, turn_text"
    )
    hooks = str(REPO_ROOT / ".claude" / "hooks")
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-c", code, hooks, str(REPO_ROOT)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr

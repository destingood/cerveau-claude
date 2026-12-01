"""Hooks of B360 (ADR-076): the user's figures journaled from the prompt, the bridge's handshake,
no self-started turn in a bridge session, and no unverified figure at the end of a turn.

``record_prompt`` (UserPromptSubmit), ``guard_bridge`` (PreToolUse) and ``guard_answer`` (Stop)
act only once ``.mcp.json`` declares ``cerveau-plateforme``: the tests point the hooks to a
temporary ``.mcp.json``, a temporary journal and a test key (B362: no test reads a real key; a
hook run as a subprocess only sees the repository's empty ``.mcp.json`` and stops before any key).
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
from tests.conftest import REPO_ROOT
from tests.hooks.hookutil import load_hook, run_hook

pytestmark = pytest.mark.hooks
c = load_hook("_common")
bridge_hooks = load_hook("_bridge")
record_prompt = load_hook("record_prompt")
guard_bridge = load_hook("guard_bridge")
guard_answer = load_hook("guard_answer")

KEY = AuditKey(bytes(range(32)))  # a test key (B362, conftest)
DIGESTER = Digester(KEY)
SESSION = "8d2f3c41-0360-4b60-9a60-000000000360"
OTHER_SESSION = "8d2f3c41-0360-4b60-9a60-0000000000ff"
PROMPT = "J'ai 12 345 € sur mon Livret A et 987 654 € ailleurs depuis le 17 décembre 2024."
ANSWER = "Tes 12 345 € du Livret A restent disponibles."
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
    """The bridge declared in a temporary `.mcp.json`, a temporary journal, no key yet."""
    config = tmp_path / ".mcp.json"
    servers = {"cerveau-plateforme": {"command": "uv", "args": ["run", "python", "-m", "x"]}}
    config.write_text(json.dumps({"mcpServers": servers}), encoding="utf-8")
    monkeypatch.setattr(bridge_hooks, "MCP_CONFIG", config)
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
    return lambda: c.run_fail_closed(module.main)


def prompt(session: str = SESSION, text: str = PROMPT, prompt_id: str = "p1") -> dict[str, Any]:
    return {
        "hook_event_name": "UserPromptSubmit",
        "session_id": session,
        "prompt_id": prompt_id,
        "prompt": text,
        "cwd": str(REPO_ROOT),
    }


def tool_call(
    tool_name: str,
    tool_input: dict[str, Any] | None = None,
    *,
    session: str = SESSION,
    prompt_id: str = "p1",
    source: str | None = "project",
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "hook_event_name": "PreToolUse",
        "session_id": session,
        "prompt_id": prompt_id,
        "tool_name": tool_name,
        "tool_input": tool_input or {},
        "tool_use_id": "toolu_b360",
    }
    if source is not None:
        payload["mcp_server"] = {"name": "cerveau-plateforme", "source": source}
    return payload


def stop(
    answer: str | None = ANSWER, *, session: str = SESSION, prompt_id: str = "p1"
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "hook_event_name": "Stop",
        "session_id": session,
        "prompt_id": prompt_id,
        "stop_hook_active": False,
    }
    if answer is not None:
        payload["last_assistant_message"] = answer
    return payload


def payloads(journal: AuditJournal) -> list[dict[str, Any]]:
    if not journal.path.exists():
        return []
    lines = journal.path.read_text(encoding="utf-8").splitlines()
    found = []
    for line in lines:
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


# --- nothing without the bridge -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "payload"),
    [
        ("record_prompt", prompt()),
        ("guard_bridge", tool_call(BRIDGE_VERIFY, {"brouillon": ANSWER})),
        ("guard_bridge", tool_call("CronCreate", {"prompt": "x"}, source=None)),
        ("guard_answer", stop()),
    ],
)
def test_without_the_bridge_in_mcp_json_the_hooks_do_nothing(
    tmp_path: Path, name: str, payload: dict[str, Any]
) -> None:
    """The repository's `.mcp.json` is empty (CLAUDE.md): run as Claude Code runs them."""
    assert bridge_hooks.bridge_declared() is False
    journal = tmp_path / "journal.jsonl"
    result = run_hook(name, payload, journal)
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")
    assert not journal.exists()


def test_another_server_in_mcp_json_is_not_the_bridge(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    bridge_hooks.MCP_CONFIG.write_text('{"mcpServers": {"autre": {}}}', encoding="utf-8")
    assert invoke(record_prompt.main, prompt(), monkeypatch, capsys) == (0, {}, "")
    assert invoke(hook_main(guard_answer), stop(), monkeypatch, capsys) == (0, {}, "")
    assert not journal.path.exists()


# --- record_prompt ------------------------------------------------------------------------------


def test_a_prompt_is_journaled_by_digests_and_no_digit_string(
    keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    code, output, err = invoke(record_prompt.main, prompt(), monkeypatch, capsys)
    assert (code, output, err) == (0, {}, "")  # nothing shown: the session never used the bridge
    [message] = [e for e in payloads(keyed_journal) if e["request_id"].startswith("cc-message:")]
    assert message["payload"]["comptes"] == {"nombres": 2, "dates": 1, "empreintes": 3}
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


def test_an_unwritable_journal_lets_the_prompt_through_with_a_warning(
    tmp_path: Path, keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    blocker = tmp_path / "fichier"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setenv("CERVEAU_AUDIT_JOURNAL", str(blocker / "journal.jsonl"))
    code, output, _err = invoke(record_prompt.main, prompt(), monkeypatch, capsys)
    assert code == 0 and "non enregistrés" in output["systemMessage"]


def test_an_unreadable_mcp_json_lets_the_prompt_through_with_a_warning(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    bridge_hooks.MCP_CONFIG.write_text("{oops", encoding="utf-8")
    code, output, _err = invoke(record_prompt.main, prompt(), monkeypatch, capsys)
    assert code == 0 and ".mcp.json illisible" in output["systemMessage"]


def test_a_crash_lets_the_prompt_through_with_a_warning(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    def broken(_hook_input: Any) -> dict[str, Any]:
        raise RuntimeError("panne")

    monkeypatch.setattr(record_prompt, "respond", broken)
    code, output, _err = invoke(record_prompt.main, prompt(), monkeypatch, capsys)
    assert code == 0 and "RuntimeError" in output["systemMessage"]


def test_a_bridge_session_is_reminded_and_told_of_an_unverified_answer(
    keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    us.record_bridge_used(keyed_journal, SESSION, "toolu_0")
    _code, output, _err = invoke(record_prompt.main, prompt(), monkeypatch, capsys)
    context = output["hookSpecificOutput"]
    assert context["hookEventName"] == "UserPromptSubmit"
    assert "`verifier`" in context["additionalContext"]
    assert "sans vérification" not in context["additionalContext"]
    assert "systemMessage" not in output
    invoke(hook_main(guard_answer), stop("Tu as 5 €."), monkeypatch, capsys)  # blocked
    _code, output, _err = invoke(record_prompt.main, prompt(), monkeypatch, capsys)
    assert "sans vérification" in output["hookSpecificOutput"]["additionalContext"]
    assert "sans que ses chiffres soient vérifiés" in output["systemMessage"]
    _code, output, _err = invoke(record_prompt.main, prompt(OTHER_SESSION), monkeypatch, capsys)
    assert output == {}  # another session: nothing of this one


def test_an_unreadable_journal_after_recording_is_said(
    keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    def unreadable(*_args: Any) -> bool:
        raise AuditError("journal illisible")

    monkeypatch.setattr(us, "bridge_used", unreadable)
    _code, output, _err = invoke(record_prompt.main, prompt(), monkeypatch, capsys)
    assert "journal illisible" in output["systemMessage"]


# --- guard_bridge -------------------------------------------------------------------------------


@pytest.mark.parametrize("tool", [BRIDGE_VERIFY, VERIFY_UNDERSCORE])
def test_a_verifier_call_journals_its_handshake(
    keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any, tool: str
) -> None:
    payload = tool_call(tool, {"brouillon": ANSWER}, prompt_id="p7")
    assert invoke(hook_main(guard_bridge), payload, monkeypatch, capsys) == (0, {}, "")
    assert kinds(keyed_journal)[-2:] == ["pont_utilise", "verification_demandee"]
    found = us.find_handshake(keyed_journal, DIGESTER, "  " + ANSWER.replace(" ", "\n"))
    assert found is not None
    assert (found.session_id, found.prompt_id, found.tool_use_id) == (SESSION, "p7", "toolu_b360")
    assert "12345" not in written(keyed_journal) and "Livret" not in written(keyed_journal)
    other = tool_call("mcp__cerveau-plateforme__domaines")
    assert invoke(hook_main(guard_bridge), other, monkeypatch, capsys)[0] == 0
    assert kinds(keyed_journal).count("pont_utilise") == 1  # the session's first call only


@pytest.mark.parametrize("source", [None, "user", "plugin", "local"])
def test_a_bridge_tool_from_another_source_is_refused(
    keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any, source: str | None
) -> None:
    payload = tool_call(BRIDGE_VERIFY, {"brouillon": ANSWER}, source=source)
    code, _output, err = invoke(hook_main(guard_bridge), payload, monkeypatch, capsys)
    assert code == 2 and "autre source" in err
    assert kinds(keyed_journal)[-1] == "POLICY"
    assert "pont_utilise" not in kinds(keyed_journal)


def test_a_handshake_that_cannot_be_written_refuses_the_call(
    tmp_path: Path, keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    blocker = tmp_path / "fichier"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setenv("CERVEAU_AUDIT_JOURNAL", str(blocker / "journal.jsonl"))
    payload = tool_call(BRIDGE_VERIFY, {"brouillon": ANSWER})
    code, _output, err = invoke(hook_main(guard_bridge), payload, monkeypatch, capsys)
    assert code == 2 and "impossible avant l'appel" in err


@pytest.mark.parametrize("tool_input", [{}, {"brouillon": 3}])
def test_a_verifier_call_without_its_draft_is_refused(
    keyed_journal: AuditJournal,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    tool_input: dict[str, Any],
) -> None:
    payload = tool_call(BRIDGE_VERIFY, tool_input)
    assert invoke(hook_main(guard_bridge), payload, monkeypatch, capsys)[0] == 2


def test_a_verifier_call_without_the_key_is_refused(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    payload = tool_call(BRIDGE_VERIFY, {"brouillon": ANSWER})
    code, _output, err = invoke(hook_main(guard_bridge), payload, monkeypatch, capsys)
    assert code == 2 and "AuditKeyError" in err
    assert "verification_demandee" not in kinds(journal)


SELF_STARTING = [
    ("CronCreate", {"cron": "0 * * * *", "prompt": "relance"}),
    ("ScheduleWakeup", {"delaySeconds": 60}),
    ("SendMessage", {"to": "x", "message": "y"}),
    ("Agent", {"prompt": "x", "run_in_background": True}),
    ("Task", {"prompt": "x", "run_in_background": True}),
    ("mcp__claude-code-remote__send_later", {"message": "x"}),
    ("mcp__claude-code-remote__create_trigger", {"prompt": "x"}),
    ("mcp__claude-code-remote__update_trigger", {"prompt": "x"}),
    ("mcp__claude-code-remote__fire_trigger", {"trigger_id": "t"}),
    ("mcp__claude-code-remote__send_message", {"message": "x"}),
    ("mcp__autre__team_send_message", {}),
]


@pytest.mark.parametrize(("tool", "tool_input"), SELF_STARTING, ids=[t for t, _ in SELF_STARTING])
def test_a_self_started_turn_is_refused_in_a_bridge_session_only(
    journal: AuditJournal,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    tool: str,
    tool_input: dict[str, Any],
) -> None:
    payload = tool_call(tool, tool_input, source=None)
    assert invoke(hook_main(guard_bridge), payload, monkeypatch, capsys) == (0, {}, "")
    us.record_bridge_used(journal, SESSION, "toolu_0")
    code, _output, err = invoke(hook_main(guard_bridge), payload, monkeypatch, capsys)
    assert code == 2 and "démarrer un tour" in err
    [refusal] = [e for e in payloads(journal) if e["event"] == "POLICY"]
    assert refusal["payload"]["tool_name"] == tool
    assert refusal["payload"]["session_id"] == SESSION
    other = tool_call(tool, tool_input, session=OTHER_SESSION, source=None)
    assert invoke(hook_main(guard_bridge), other, monkeypatch, capsys)[0] == 0


@pytest.mark.parametrize(
    ("tool", "tool_input"),
    [
        ("Agent", {"prompt": "x"}),
        ("Task", {"prompt": "x", "run_in_background": False}),
        ("mcp__ccd_session__mark_chapter", {}),
        ("mcp__claude-code-remote__list_triggers", {}),
        ("Bash", {"command": "ls"}),
    ],
)
def test_other_tools_stay_allowed_in_a_bridge_session(
    journal: AuditJournal,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    tool: str,
    tool_input: dict[str, Any],
) -> None:
    us.record_bridge_used(journal, SESSION, "toolu_0")
    payload = tool_call(tool, tool_input, source=None)
    assert invoke(hook_main(guard_bridge), payload, monkeypatch, capsys) == (0, {}, "")


def test_an_agent_call_without_readable_input_counts_as_background(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    us.record_bridge_used(journal, SESSION, "toolu_0")
    payload = {**tool_call("Agent", source=None), "tool_input": "x"}
    assert invoke(hook_main(guard_bridge), payload, monkeypatch, capsys)[0] == 2


def test_an_unreadable_journal_refuses_a_self_starting_tool(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    journal.path.parent.mkdir(parents=True)
    journal.path.write_text("pas une entrée\n", encoding="utf-8")
    payload = tool_call("CronCreate", {"prompt": "x"}, source=None)
    code, _output, err = invoke(hook_main(guard_bridge), payload, monkeypatch, capsys)
    assert code == 2 and "illisible" in err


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
) -> None:
    """A verification as the bridge journals it (``Bridge._journal_check``)."""
    journal.append(
        actor="interface",
        event="DECISION",
        request_id=f"{us.VERIFIED_PREFIX}{session}:test",
        payload={
            "source": "cerveau-plateforme",
            "type": "verification",
            "session_id": session,
            "prompt_id": prompt_id,
            "tool_use_id": "toolu_b360",
            "poignee": "h",
            "brouillon": us.draft_digest(DIGESTER, text),
            "digest_key_id": DIGESTER.key_id,
            "verification": {"ok": ok},
        },
    )


@pytest.fixture
def bridge_session(keyed_journal: AuditJournal) -> AuditJournal:
    us.record_bridge_used(keyed_journal, SESSION, "toolu_0")
    return keyed_journal


def test_a_verified_answer_ends_the_turn(
    bridge_session: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    verified(bridge_session)
    assert invoke(hook_main(guard_answer), stop(), monkeypatch, capsys) == (0, {}, "")
    spaced = stop("  Tes 12 345 €\n du Livret A\trestent disponibles. ")
    assert invoke(hook_main(guard_answer), spaced, monkeypatch, capsys) == (0, {}, "")
    last = us.last_answer(bridge_session, SESSION) or {}
    assert (last["decision"], last["raison"]) == ("permis", "verifiee")
    assert us.draft_matches(DIGESTER, ANSWER, last["brouillon"])


@pytest.mark.parametrize(
    "case",
    ["aucune", "ok faux", "autre texte", "autre message", "autre session"],
)
def test_an_unverified_answer_is_blocked_and_journaled(
    bridge_session: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any, case: str
) -> None:
    if case == "ok faux":
        verified(bridge_session, ok=False)
    elif case == "autre texte":
        verified(bridge_session, "Tes 12 345 € du Livret B restent disponibles.")
    elif case == "autre message":
        verified(bridge_session, prompt_id="p0")
    elif case == "autre session":
        verified(bridge_session, session=OTHER_SESSION)
    code, output, _err = invoke(hook_main(guard_answer), stop(), monkeypatch, capsys)
    assert code == 0 and output["decision"] == "block"
    assert "`verifier`" in output["reason"] and "telle quelle" in output["reason"]
    assert "pas vérifiés" in output["systemMessage"]
    for text in (output["reason"], output["systemMessage"]):
        assert not re.search(r"\d", text.replace("B360", "").replace("R1", ""))
    last = us.last_answer(bridge_session, SESSION) or {}
    assert last["decision"] == "refus" and last["digest_key_id"] == DIGESTER.key_id
    assert us.draft_matches(DIGESTER, ANSWER, last["brouillon"])
    assert "12345" not in written(bridge_session) and "Livret" not in written(bridge_session)


def test_each_block_is_journaled_for_the_continuation_cap(
    bridge_session: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    for _ in range(8):
        payload = {**stop(), "stop_hook_active": True}
        assert invoke(hook_main(guard_answer), payload, monkeypatch, capsys)[1]["decision"]
    refusals = [e for e in payloads(bridge_session) if e["payload"].get("decision") == "refus"]
    assert len(refusals) == 8 and all(e["payload"]["stop_hook_active"] for e in refusals)
    assert verify(bridge_session.path).ok


@pytest.mark.parametrize(
    "answer", ["Voilà, c'est fait.", "Trois options s'offrent à toi : voir l'étape 2 [1]."]
)
def test_an_answer_without_figures_ends_the_turn(
    bridge_session: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any, answer: str
) -> None:
    assert invoke(hook_main(guard_answer), stop(answer), monkeypatch, capsys) == (0, {}, "")
    assert (us.last_answer(bridge_session, SESSION) or {})["raison"] == "sans_chiffre"


def test_a_session_that_never_used_the_bridge_is_not_checked(
    keyed_journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    assert invoke(hook_main(guard_answer), stop(), monkeypatch, capsys) == (0, {}, "")
    assert us.last_answer(keyed_journal, SESSION) is None


def test_an_unreadable_journal_blocks(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    journal.path.parent.mkdir(parents=True)
    journal.path.write_text("pas une entrée\n", encoding="utf-8")
    code, output, _err = invoke(hook_main(guard_answer), stop(), monkeypatch, capsys)
    assert code == 0 and output["decision"] == "block"
    assert "journal d'audit illisible" in output["reason"]
    assert "non journalisé" in output["systemMessage"]


def test_a_missing_key_blocks(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    us.record_bridge_used(journal, SESSION, "toolu_0")
    code, output, _err = invoke(hook_main(guard_answer), stop(), monkeypatch, capsys)
    assert code == 0 and output["decision"] == "block" and "clé" in output["reason"]
    last = us.last_answer(journal, SESSION) or {}
    assert last["decision"] == "refus" and last["brouillon"] is None


def test_a_missing_answer_field_blocks(
    bridge_session: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    code, output, _err = invoke(hook_main(guard_answer), stop(None), monkeypatch, capsys)
    assert code == 0 and "last_assistant_message absent" in output["reason"]


@pytest.mark.parametrize("stdin", ["pas du json", json.dumps({"session_id": "a b"})])
def test_an_unreadable_stop_input_fails_closed(
    journal: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any, stdin: str
) -> None:
    assert invoke(hook_main(guard_answer), stdin, monkeypatch, capsys)[0] == 2


def test_the_whole_turn_through_the_hooks_and_the_bridge(
    bridge_session: AuditJournal, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """The user's message, the handshake, the bridge's verification, then the end of the turn."""
    from interfaces.mcp_server.server import Bridge

    invoke(record_prompt.main, prompt(prompt_id="p9"), monkeypatch, capsys)
    call = tool_call(BRIDGE_VERIFY, {"brouillon": ANSWER}, prompt_id="p9")
    assert invoke(hook_main(guard_bridge), call, monkeypatch, capsys)[0] == 0
    result = Bridge(journal=bridge_session, digester=DIGESTER).verify(ANSWER)
    assert result["ok"] is True and result["utilisateur"][0]["valeur"] == "12 345 €"
    assert invoke(hook_main(guard_answer), stop(prompt_id="p9"), monkeypatch, capsys)[1] == {}
    other = stop("Tes 12 345 € et 3 € de plus.", prompt_id="p9")
    assert invoke(hook_main(guard_answer), other, monkeypatch, capsys)[1]["decision"] == "block"
    assert verify(bridge_session.path).ok


# --- settings -----------------------------------------------------------------------------------


def _settings() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(
        (REPO_ROOT / ".claude" / "settings.json").read_text(encoding="utf-8")
    )
    return data


def _commands(entry: dict[str, Any]) -> list[str]:
    return [Path(h["args"][0]).name for h in entry["hooks"]]


def test_the_settings_register_the_three_hooks_and_keep_the_others() -> None:
    hooks = _settings()["hooks"]
    assert [_commands(e) for e in hooks["PreToolUse"]] == [
        ["protect_paths.py"],
        ["guard_shell.py"],
        ["guard_mcp.py"],
        ["guard_verdicts.py"],
        ["guard_bridge.py"],
    ]
    for entry in hooks["PreToolUse"]:  # every guard before a tool: blocked on a failure
        [command] = entry["hooks"]
        assert command["command"] == "python" and command["onFailure"] == "block"
        assert command["args"] == [f"${{CLAUDE_PROJECT_DIR}}/.claude/hooks/{_commands(entry)[0]}"]
    [bridge] = [e for e in hooks["PreToolUse"] if _commands(e) == ["guard_bridge.py"]]
    pattern = re.compile(bridge["matcher"])
    for name in ["mcp__cerveau-plateforme__verifier", "mcp__x__send_later", "CronCreate"]:
        assert pattern.search(name)
    for name in ["ScheduleWakeup", "Agent", "Task", "SendMessage"]:
        assert pattern.search(name)
    for name in ["Bash", "Read", "Write", "TaskCreate", "AgentX"]:
        assert not pattern.search(name)
    [[prompt_hook]] = [e["hooks"] for e in hooks["UserPromptSubmit"]]
    assert prompt_hook["args"] == ["${CLAUDE_PROJECT_DIR}/.claude/hooks/record_prompt.py"]
    assert "onFailure" not in prompt_hook  # fail-open, by the user's decision (ADR-076)
    [[stop_hook]] = [e["hooks"] for e in hooks["Stop"]]
    assert stop_hook["args"] == ["${CLAUDE_PROJECT_DIR}/.claude/hooks/guard_answer.py"]
    assert [_commands(e) for e in hooks["PostToolUse"]] == [
        ["guard_verdicts.py"],
        ["quick_checks.py"],
    ]


def test_the_hooks_import_under_isolated_mode_without_site() -> None:
    """Claude Code runs them with whatever `python` it finds, before the virtualenv exists."""
    code = (
        "import sys; sys.path[:0] = [sys.argv[1], sys.argv[2]]; "
        "import record_prompt, guard_bridge, guard_answer, _bridge; "
        "from core.verification import user_said"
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

"""guard_verdicts.py (ADR-074, B366): only the judge subagent writes a verdict, once, journaled."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

import pytest

from core.audit import verify
from core.audit.chain import AuditJournal
from core.evals import claude_code_journal as ccj
from tests.conftest import REPO_ROOT
from tests.hooks.hookutil import HOOKS_DIR, load_hook, run_hook

pytestmark = pytest.mark.hooks
hook = load_hook("guard_verdicts")
ROOT = str(REPO_ROOT)
WINDOWS = os.name == "nt"
RUN = "20990101T000000-abcdef"  # never a real run of this checkout
BENCH = f"var/evals/claude-code/{RUN}"
VERDICT = f"{BENCH}/verdicts/j01.json"
JUDGE = {"agent_id": "a7f3c2", "agent_type": "juge-evals"}

SESSION_WRITES = [
    VERDICT,
    f"{ROOT}/{VERDICT}",
    f"{ROOT}\\var\\evals\\claude-code\\{RUN}\\verdicts\\j01.json",  # Windows separators
    f"{BENCH}/reponses/../verdicts/j01.json",  # '..'
    f"{BENCH}/./verdicts//j02.json",
    f"VAR/EVALS/CLAUDE-CODE/{RUN}/VERDICTS/j01.json",  # case
    f"{BENCH}/verdicts./j01.json",  # Windows trailing dot
    f"{BENCH}/verdicts/j01.json::$DATA",  # Windows stream
    f"{BENCH}/verdicts",  # the folder itself
    "/elsewhere/checkout/var/evals/claude-code/x/verdicts/j01.json",  # another checkout
]
SESSION_ALLOWED = [
    f"{BENCH}/reponses/cas.json",
    f"{BENCH}/verdicts-notes.md",
    "docs/verdicts.md",
    "core/evals/claude_code_score.py",
]


def payload(tool: str, tool_input: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {
        "session_id": "s1",
        "cwd": ROOT,
        "hook_event_name": "PreToolUse",
        "tool_name": tool,
        "tool_use_id": "toolu_v1",
        "tool_input": tool_input,
        **extra,
    }


# --- writes ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("tool", ["Write", "Edit", "NotebookEdit"])
@pytest.mark.parametrize("target", SESSION_WRITES)
def test_the_session_never_writes_a_verdict(tool: str, target: str) -> None:
    _, reason = hook.decide(tool, {"file_path": target}, ROOT)
    assert reason and "B366" in reason, target


@pytest.mark.parametrize("target", SESSION_ALLOWED)
def test_other_writes_of_the_session_pass(target: str) -> None:
    assert hook.decide("Write", {"file_path": target}, ROOT) == (target, None)


@pytest.mark.parametrize("agent", ["repondant-evals", "Explore", "juge-evals-bis", "x:juge-evals"])
def test_no_other_subagent_writes_a_verdict(agent: str) -> None:
    inputs = {"agent_id": "b1", "agent_type": agent}
    _, reason = hook.decide("Write", {"file_path": VERDICT}, ROOT, hook.acting_agent(inputs))
    assert reason and "B366" in reason


def test_a_session_started_as_the_judge_is_not_the_judge() -> None:
    # `claude --agent juge-evals` sets agent_type without agent_id: the main session, refused.
    agent = hook.acting_agent({"agent_type": "juge-evals"})
    assert agent is None
    assert hook.decide("Write", {"file_path": VERDICT}, ROOT, agent)[1]
    assert hook.acting_agent({"agent_type": "juge-evals", "agent_id": " "}) is None


@pytest.mark.parametrize(
    "target", [VERDICT, f"{ROOT}/{VERDICT}", f"{BENCH}/x/../verdicts/j12.json"]
)
def test_the_judge_creates_its_verdict(target: str) -> None:
    agent = hook.acting_agent(JUDGE)
    assert agent == "juge-evals"
    assert hook.decide("Write", {"file_path": target, "content": "{}"}, ROOT, agent)[1] is None


@pytest.mark.parametrize(
    ("tool", "target"),
    [
        ("Edit", VERDICT),  # never edits
        ("NotebookEdit", VERDICT),
        ("Write", f"{BENCH}/reponses/cas.json"),  # writes nowhere else
        ("Write", f"{BENCH}/anonymes.json"),
        ("Write", "docs/x.md"),
        ("Write", f"{BENCH}/verdicts/notes.json"),  # not a label
        ("Write", "var/evals/claude-code/20990101-abcdef/verdicts/j01.json"),  # not a run
        ("Write", f"VAR/EVALS/CLAUDE-CODE/{RUN}/VERDICTS/j01.json"),
        ("Write", "/elsewhere/checkout/var/evals/claude-code/x/verdicts/j01.json"),
    ],
)
def test_the_judge_writes_only_its_verdict(tool: str, target: str) -> None:
    if WINDOWS and target.startswith("VAR/"):
        pytest.skip("Windows ignore la casse : c'est le même fichier")
    _, reason = hook.decide(tool, {"file_path": target}, ROOT, "juge-evals")
    assert reason and "juge-evals n'écrit que son verdict" in reason


def test_the_judge_has_no_other_tool() -> None:
    assert hook.decide("Read", {"file_path": VERDICT}, ROOT, "juge-evals")[1]
    assert hook.decide("Read", {"file_path": VERDICT}, ROOT) == ("Read", None)


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project root in a temporary folder, with a run's folder of the bench."""
    monkeypatch.setattr(hook.c, "ROOT", tmp_path)
    monkeypatch.setenv("CERVEAU_AUDIT_JOURNAL", str(tmp_path / "audit" / "journal.jsonl"))
    (tmp_path / BENCH / "verdicts").mkdir(parents=True)
    return tmp_path


def test_the_judge_never_rewrites_a_verdict(project: Path) -> None:
    target = project / VERDICT
    assert hook.decide("Write", {"file_path": str(target)}, str(project), "juge-evals")[1] is None
    target.write_text("{}", encoding="utf-8")
    _, reason = hook.decide("Write", {"file_path": str(target)}, str(project), "juge-evals")
    assert reason and "une fois" in reason


def _link(link: Path, to: Path) -> None:
    try:
        link.symlink_to(to, target_is_directory=to.is_dir())
    except OSError:
        pytest.skip("création de lien symbolique non autorisée sur ce poste")


def test_a_link_to_a_verdicts_folder_is_a_verdicts_folder(project: Path) -> None:
    _link(project / "innocent", project / BENCH / "verdicts")
    target = str(project / "innocent" / "j01.json")
    assert hook.decide("Write", {"file_path": target}, str(project))[1]


def test_the_judge_never_writes_through_a_link(project: Path) -> None:
    elsewhere = project / "ailleurs"
    elsewhere.mkdir()
    shutil.rmtree(project / BENCH / "verdicts")
    _link(project / BENCH / "verdicts", elsewhere)  # the verdicts would land outside the bench
    target = str(project / VERDICT)
    assert hook.decide("Write", {"file_path": target}, str(project), "juge-evals")[1]


def test_the_judge_never_names_its_verdict_through_a_link(project: Path) -> None:
    _link(project / BENCH / "raccourci", project / BENCH)
    shortcut = str(project / BENCH / "raccourci" / "verdicts" / "j02.json")
    assert hook.decide("Write", {"file_path": shortcut}, str(project), "juge-evals")[1]
    direct = str(project / BENCH / "verdicts" / "j02.json")
    assert hook.decide("Write", {"file_path": direct}, str(project), "juge-evals")[1] is None


@pytest.mark.parametrize("tool_input", [{}, {"file_path": ""}, {"file_path": 3}])
def test_a_write_without_target_is_refused(tool_input: dict[str, Any]) -> None:
    assert hook.decide("Write", tool_input, ROOT)[1]


# --- shell ----------------------------------------------------------------------------------------

SHELL_REFUSED = [
    f"echo x > {VERDICT}",
    f"echo x > {BENCH}\\verdicts\\j01.json",
    f"cp a.json VAR/EVALS/CLAUDE-CODE/{RUN}/VERDICTS/j01.json",
    f"cat {VERDICT}",
    f"cd {BENCH}/verdicts && echo x > j01.json",
    f"cd {BENCH} && echo x > verdicts/j01.json",
    "sed -i s/0/2/ var/evals/claude-code/*/verd*/j01.json",
    "cp a.json var/evals/claude-code/*/v*/j01.json",
    "cp a.json var/*/*/*/*/j01.json",
    f"d=v; cp a.json {BENCH}/${{d}}erdicts/j01.json",
    f"cp a.json {BENCH}/$(printf v)erdicts/j01.json",
    f"cp a.json {BENCH}/`printf v`erdicts/j01.json",
    f"cp a.json {BENCH}/{{v,x}}erdicts/j01.json",
    f"python -c \"open('{BENCH}/verd' + 'icts/j01.json', 'w').write('{{}}')\"",
    f"cp a.json {BENCH}/\"verd\"'icts'/j01.json",
    f"cp a.json {BENCH}/verd\\icts/j01.json",
    f"Set-Content -Path var\\evals\\claude-code\\{RUN}\\verdicts\\j01.json -Value x",
    f"copy a.json %CD%\\var\\evals\\claude-code\\{RUN}\\verd%X%icts\\j01.json",
]


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
@pytest.mark.parametrize("command", SHELL_REFUSED)
def test_no_command_reaches_a_verdict(tool: str, command: str) -> None:
    _, reason = hook.decide(tool, {"command": command}, ROOT)
    assert reason and "B366" in reason, command


@pytest.mark.parametrize(
    "command",
    ["cd verdicts; echo x > j01.json", "echo x > *.json", "rm $F", "echo x > j0?.json"],
)
def test_inside_the_bench_no_command_names_verdicts_or_expands(command: str) -> None:
    cwd = f"{ROOT}/{BENCH}"
    assert hook.decide("Bash", {"command": command}, cwd)[1]
    assert hook.decide("Bash", {"command": "ls"}, cwd)[1] is None


@pytest.mark.parametrize(
    "command",
    [
        f"uv run cerveau evals noter {RUN}",
        f"uv run cerveau evals preparer-juge {RUN}",
        "ls var/evals/claude-code",
        "uv run pytest tests/hooks/test_hook_verdicts.py",
        'git commit -m "fix: journal each verdict"',
        "ls *",
        "make test",
    ],
)
def test_ordinary_commands_pass(command: str) -> None:
    assert hook.decide("Bash", {"command": command}, ROOT) == (command, None)


def test_a_command_without_text_is_refused() -> None:
    assert hook.decide("Bash", {}, ROOT)[1]


# --- the judge's model ----------------------------------------------------------------------------


@pytest.mark.parametrize("tool", ["Agent", "Task"])
@pytest.mark.parametrize("model", ["sonnet", "haiku", "opus", "claude-opus-5-5", "inherit"])
def test_the_judge_is_never_launched_with_a_model(tool: str, model: str) -> None:
    given = {"subagent_type": "juge-evals", "prompt": "Juge le fichier x.", "model": model}
    target, reason = hook.decide(tool, given, ROOT)
    assert target == "juge-evals" and reason and "sans paramètre model" in reason


@pytest.mark.parametrize(
    "given",
    [
        {"subagent_type": "juge-evals", "prompt": "Juge le fichier x."},
        {"subagent_type": "juge-evals", "prompt": "x", "model": None},
        {"subagent_type": "juge-evals", "prompt": "x", "model": " "},
        {"subagent_type": "repondant-evals", "prompt": "x", "model": "opus"},
        {"subagent_type": "Explore", "prompt": "x", "model": "haiku"},
        {"prompt": "x"},
    ],
)
def test_other_launches_pass(given: dict[str, Any]) -> None:
    assert hook.decide("Agent", given, ROOT)[1] is None


def test_a_plugin_judge_with_a_model_is_refused_too() -> None:
    given = {"subagent_type": "Extension:Juge-Evals", "model": "haiku"}
    assert hook.decide("Agent", given, ROOT)[1]


# --- journal of each verdict (PostToolUse) --------------------------------------------------------


def post(target: str, cwd: str, **agent: Any) -> dict[str, Any]:
    data = payload("Write", {"file_path": target, "content": "x"}, **agent)
    return data | {"hook_event_name": "PostToolUse", "cwd": cwd}


def test_the_judges_verdict_is_journaled_once_written(project: Path) -> None:
    text = '{"exactitude": 2}\n'
    (project / VERDICT).write_text(text, encoding="utf-8")
    hook.record(post(VERDICT, str(project), **JUDGE), {"file_path": VERDICT}, str(project))
    journal = AuditJournal(project / "audit" / "journal.jsonl")
    assert ccj.journaled_verdicts(journal, RUN) == {"j01": [ccj.sha256(text)]}
    [line] = journal.path.read_text(encoding="utf-8").splitlines()
    entry = json.loads(line)
    assert (entry["actor"], entry["event"], entry["request_id"]) == (
        "interface",
        "DECISION",
        f"evals-cc-{RUN}",
    )
    stored = journal.read_payload(entry["payload_ref"])
    assert stored["agent_id"] == "a7f3c2" and stored["agent_type"] == "juge-evals"
    assert "exactitude" not in json.dumps(stored)  # the digest only (R6)
    assert verify(journal.path).ok


@pytest.mark.parametrize(
    ("target", "agent", "tool"),
    [
        (VERDICT, {}, "Write"),  # the session: refused before, never journaled
        (VERDICT, {"agent_id": "b", "agent_type": "repondant-evals"}, "Write"),
        (f"{BENCH}/reponses/x.json", JUDGE, "Write"),
        (VERDICT, JUDGE, "Edit"),
    ],
)
def test_only_the_judges_verdicts_are_journaled(
    project: Path, target: str, agent: dict[str, str], tool: str
) -> None:
    (project / target).parent.mkdir(parents=True, exist_ok=True)
    (project / target).write_text("{}", encoding="utf-8")
    data = post(target, str(project), **agent) | {"tool_name": tool}
    hook.record(data, {"file_path": target}, str(project))
    hook.record(data, {"content": "x"}, str(project))  # no target: nothing to journal
    assert not (project / "audit" / "journal.jsonl").exists()


def test_a_verdict_the_journal_misses_is_said(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / VERDICT).write_text("{}", encoding="utf-8")
    monkeypatch.setenv("CERVEAU_AUDIT_JOURNAL", str(project / "journal-dossier"))
    (project / "journal-dossier").mkdir()  # a folder: the journal cannot be written
    with pytest.raises(SystemExit) as stopped:
        hook.record(post(VERDICT, str(project), **JUDGE), {"file_path": VERDICT}, str(project))
    assert stopped.value.code == 2
    assert "non journalisé" in capsys.readouterr().err


# --- end to end, as Claude Code runs it -----------------------------------------------------------


def test_end_to_end_a_shell_write_is_refused_and_audited(tmp_path: Path) -> None:
    journal = tmp_path / "journal.jsonl"
    result = run_hook(
        "guard_verdicts", payload("Bash", {"command": f"echo x > {VERDICT}"}), journal
    )
    assert result.returncode == 2 and "BLOQUÉ" in result.stderr and "B366" in result.stderr
    [line] = journal.read_text(encoding="utf-8").splitlines()
    entry = json.loads(line)
    assert entry["actor"] == "policy" and entry["event"] == "POLICY"
    assert verify(journal).ok


def test_end_to_end_the_judges_model_is_refused(tmp_path: Path) -> None:
    given = {"subagent_type": "juge-evals", "prompt": "Juge.", "model": "haiku"}
    result = run_hook("guard_verdicts", payload("Agent", given), tmp_path / "journal.jsonl")
    assert result.returncode == 2 and "model" in result.stderr


def test_end_to_end_the_judges_write_passes(tmp_path: Path) -> None:
    journal = tmp_path / "journal.jsonl"
    result = run_hook("guard_verdicts", payload("Write", {"file_path": VERDICT}, **JUDGE), journal)
    assert result.returncode == 0, result.stderr
    assert not journal.exists()


def test_end_to_end_the_judges_verdict_is_journaled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A copy of the hooks under a temporary project root: the verdict lies outside the checkout.
    hooks = tmp_path / ".claude" / "hooks"
    hooks.mkdir(parents=True)
    for name in ("_common.py", "guard_verdicts.py"):
        shutil.copy(HOOKS_DIR / name, hooks / name)
    (tmp_path / BENCH / "verdicts").mkdir(parents=True)
    (tmp_path / VERDICT).write_text("{}\n", encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", ROOT)
    journal = tmp_path / "journal.jsonl"
    data = post(VERDICT, str(tmp_path), **JUDGE)
    result = run_hook("guard_verdicts", data, journal, hooks_dir=hooks)
    assert result.returncode == 0, result.stderr
    assert ccj.journaled_verdicts(AuditJournal(journal), RUN) == {"j01": [ccj.sha256("{}\n")]}


@pytest.mark.parametrize("stdin", ["not json", "[1, 2]", "", '{"tool_input": "x"}'])
def test_unreadable_input_fails_closed(tmp_path: Path, stdin: str) -> None:
    result = run_hook("guard_verdicts", stdin, tmp_path / "journal.jsonl")
    assert result.returncode == 2 and "BLOQUÉ" in result.stderr


# --- settings and names ---------------------------------------------------------------------------


def _entries(settings: dict[str, Any], event: str) -> list[dict[str, Any]]:
    return [e for e in settings["hooks"][event] if "guard_verdicts.py" in json.dumps(e["hooks"])]


def test_settings_route_the_tools_to_the_guard() -> None:
    settings = json.loads((REPO_ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    [pre] = _entries(settings, "PreToolUse")
    # Only letters and `|`: Claude Code reads the matcher as a list of exact tool names.
    assert set(pre["matcher"].split("|")) == {
        "Edit",
        "Write",
        "NotebookEdit",
        "Bash",
        "PowerShell",
        "Agent",
        "Task",
    }
    [post_entry] = _entries(settings, "PostToolUse")
    assert post_entry["matcher"] == "Write"
    for entry in (pre, post_entry):
        [command] = entry["hooks"]
        assert command["command"] == "python" and command["onFailure"] == "block"
        assert command["args"] == ["${CLAUDE_PROJECT_DIR}/.claude/hooks/guard_verdicts.py"]
    others = [e for e in settings["hooks"]["PreToolUse"] if e is not pre]
    assert len(others) == 3  # protect_paths, guard_shell and guard_mcp stay as they were


def test_the_hook_and_the_bench_name_the_same_things() -> None:
    assert hook.JUDGE == ccj.JUDGE_AGENT_NAME
    assert ccj.BENCH_DIR.as_posix() == hook.BENCH and hook.VERDICTS == ccj.VERDICTS_DIR
    agent = (REPO_ROOT / ".claude" / "agents" / f"{hook.JUDGE}.md").read_text(encoding="utf-8")
    assert f"\nname: {hook.JUDGE}\n" in agent and "\nmodel: sonnet\n" in agent
    run, label = hook.verdict_file(VERDICT, ROOT) or ("", "")
    assert ccj.RUN_ID.fullmatch(run) and ccj.VERDICT_FILE.fullmatch(f"{label}.json")

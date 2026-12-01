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
OLD_RUN = "20981231T000000-abcdef"
BENCH = f"var/evals/claude-code/{RUN}"
VERDICT = f"{BENCH}/verdicts/j01.json"
JUDGE_FILE = f"{BENCH}/juge/j01.md"
JUDGE = {"agent_id": "a7f3c2", "agent_type": "juge-evals"}
OTHER_JUDGE = {"agent_id": "b8e4d1", "agent_type": "juge-evals"}


@pytest.fixture(autouse=True)
def _no_model_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("CLAUDE_CODE_SUBAGENT_MODEL_FORCE", "CLAUDE_CODE_SUBAGENT_MODEL"):
        monkeypatch.delenv(name, raising=False)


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


# --- writes of the session and of other subagents -------------------------------------------------

SESSION_WRITES = [
    VERDICT,
    f"{ROOT}/{VERDICT}",
    f"{ROOT}\\var\\evals\\claude-code\\{RUN}\\verdicts\\j01.json",  # Windows separators
    f"{BENCH}/reponses/../verdicts/j01.json",  # '..'
    f"{BENCH}/./verdicts//j02.json",
    f"var/evals//claude-code/{RUN}/verdicts/j01.json",
    f"VAR/EVALS/CLAUDE-CODE/{RUN}/VERDICTS/j01.json",  # case
    f"{BENCH}/verdicts./j01.json",  # Windows trailing dot
    f"{BENCH}/verdicts/j01.json::$DATA",  # Windows stream
    f"{BENCH}/verdicts",  # the folder itself
    JUDGE_FILE,  # the judge files and their table: what the judge reads
    f"{BENCH}/anonymes.json",
    "/elsewhere/checkout/var/evals/claude-code/x/verdicts/j01.json",  # another checkout
]
SESSION_ALLOWED = [
    f"{BENCH}/reponses/cas.json",
    f"{BENCH}/verdicts-notes.md",
    "docs/verdicts.md",
    "core/evals/claude_code_score.py",
]


@pytest.mark.parametrize("tool", ["Write", "Edit", "MultiEdit", "NotebookEdit"])
@pytest.mark.parametrize("target", SESSION_WRITES)
def test_the_session_never_writes_a_verdict(tool: str, target: str) -> None:
    _, reason = hook.decide(tool, {"file_path": target}, ROOT)
    assert reason and "B366" in reason, target


@pytest.mark.parametrize("target", SESSION_ALLOWED)
def test_other_writes_of_the_session_pass(target: str) -> None:
    assert hook.decide("Write", {"file_path": target}, ROOT) == (target, None)
    assert hook.decide("Read", {"file_path": target}, ROOT) == ("Read", None)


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
    assert hook.decide("Read", {}, ROOT, "juge-evals")[1]  # the judge never goes through decide


@pytest.mark.parametrize("tool_input", [{}, {"file_path": ""}, {"file_path": 3}])
def test_a_write_without_target_is_refused(tool_input: dict[str, Any]) -> None:
    assert hook.decide("Write", tool_input, ROOT)[1]


def _link(link: Path, to: Path) -> None:
    try:
        link.symlink_to(to, target_is_directory=to.is_dir())
    except OSError:
        pytest.skip("création de lien symbolique non autorisée sur ce poste")


# --- a prepared run in a temporary project --------------------------------------------------------


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project root in a temporary folder, with RUN prepared after OLD_RUN."""
    monkeypatch.setattr(hook.c, "ROOT", tmp_path)
    monkeypatch.setenv("CERVEAU_AUDIT_JOURNAL", str(tmp_path / "audit" / "journal.jsonl"))
    prepare(tmp_path, OLD_RUN)
    prepare(tmp_path, RUN)
    return tmp_path


def prepare(root: Path, run: str) -> None:
    """What `cerveau evals preparer-juge` leaves: judge files, their table, its journal entry."""
    bench = root / "var" / "evals" / "claude-code" / run
    (bench / "juge").mkdir(parents=True)
    (bench / "verdicts").mkdir()
    table = json.dumps({"juge": "sonnet", "anonymes": {"j01": "a", "j02": "b"}, "reponses": {}})
    (bench / "anonymes.json").write_text(table, encoding="utf-8")
    for label in ("j01", "j02"):
        (bench / "juge" / f"{label}.md").write_text("Fichier de juge.", encoding="utf-8")
    AuditJournal(root / "audit" / "journal.jsonl").append(
        actor="interface",
        event="DECISION",
        request_id=ccj.request_id(run),
        payload={"status": ccj.STATUS, "etape": "juge", "run": run, "anonymes": ccj.sha256(table)},
    )


def journal_of(root: Path) -> AuditJournal:
    return AuditJournal(root / "audit" / "journal.jsonl")


def judge_call(
    root: Path, tool: str, tool_input: dict[str, Any], who: dict[str, str] = JUDGE
) -> str | None:
    return hook.judge_decide(payload(tool, tool_input, **who), tool, tool_input, str(root))[1]


def read_then_write(root: Path, label: str = "j01", who: dict[str, str] = JUDGE) -> str | None:
    assert judge_call(root, "Read", {"file_path": f"{BENCH}/juge/{label}.md"}, who) is None
    return judge_call(root, "Write", {"file_path": f"{BENCH}/verdicts/{label}.json"}, who)


def post(target: str, cwd: str, content: str, **agent: Any) -> dict[str, Any]:
    data = payload("Write", {"file_path": target, "content": content}, **agent)
    return data | {"hook_event_name": "PostToolUse", "cwd": cwd}


def written(root: Path, label: str, text: str, who: dict[str, str] = JUDGE) -> None:
    """The judge's Write done, then the PostToolUse hook."""
    target = f"{BENCH}/verdicts/{label}.json"
    # newline="": the bytes the judge sent, as the Write tool writes them (no \n -> \r\n on Windows)
    (root / target).write_text(text, encoding="utf-8", newline="")
    data = post(target, str(root), text, **who)
    hook.record(data, data["tool_input"], str(root))


# --- the judge ------------------------------------------------------------------------------------


def test_the_judge_reads_its_file_then_writes_its_verdict_once(project: Path) -> None:
    assert read_then_write(project) is None
    assert ccj.readings(journal_of(project), RUN) == [("j01", "a7f3c2")]
    assert judge_call(project, "Read", {"file_path": JUDGE_FILE}) is None  # again: no new entry
    assert ccj.readings(journal_of(project), RUN) == [("j01", "a7f3c2")]
    text = '{"exactitude": 2}\n'
    written(project, "j01", text)
    assert ccj.journaled_verdicts(journal_of(project), RUN) == {"j01": [ccj.sha256(text)]}
    stored = ccj.verdict_entries(journal_of(project), RUN)[0]
    assert stored["agent_id"] == "a7f3c2" and "exactitude" not in json.dumps(stored)  # R6
    assert verify(journal_of(project).path).ok
    # Once journaled, never again: neither this judge nor this label.
    assert judge_call(project, "Write", {"file_path": f"{BENCH}/verdicts/j01.json"})
    (project / VERDICT).unlink()
    reason = judge_call(project, "Write", {"file_path": VERDICT})
    assert reason and "déjà écrit" in reason


def test_a_judge_never_writes_without_reading_its_file(project: Path) -> None:
    reason = judge_call(project, "Write", {"file_path": VERDICT})
    assert reason and "pas le fichier de juge" in reason


def test_one_judge_one_label(project: Path) -> None:
    """B366, finding 4: a judge steered by the answer it reads (R5) cannot write another case."""
    assert judge_call(project, "Read", {"file_path": JUDGE_FILE}) is None
    assert judge_call(project, "Read", {"file_path": f"{BENCH}/juge/j02.md"})  # a second label
    assert judge_call(project, "Write", {"file_path": f"{BENCH}/verdicts/j02.json"})
    other = {"file_path": JUDGE_FILE}
    assert judge_call(project, "Read", other, OTHER_JUDGE)  # a label already taken
    assert read_then_write(project, "j02", OTHER_JUDGE) is None


def test_the_judge_writes_only_in_the_last_prepared_run(project: Path) -> None:
    old = f"var/evals/claude-code/{OLD_RUN}"
    reason = judge_call(project, "Read", {"file_path": f"{old}/juge/j01.md"})
    assert reason and "dernier run préparé" in reason
    assert judge_call(project, "Write", {"file_path": f"{old}/verdicts/j01.json"})
    table = project / BENCH / "anonymes.json"
    table.write_text(table.read_text(encoding="utf-8") + " ", encoding="utf-8")
    reason = judge_call(project, "Read", {"file_path": JUDGE_FILE})
    assert reason and "table du juge" in reason
    table.unlink()
    assert judge_call(project, "Read", {"file_path": JUDGE_FILE})


def test_nothing_prepared_nothing_judged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hook.c, "ROOT", tmp_path)
    monkeypatch.setenv("CERVEAU_AUDIT_JOURNAL", str(tmp_path / "audit" / "journal.jsonl"))
    assert judge_call(tmp_path, "Read", {"file_path": JUDGE_FILE})


def test_the_judge_never_rewrites_an_existing_file(project: Path) -> None:
    assert judge_call(project, "Read", {"file_path": JUDGE_FILE}) is None
    (project / VERDICT).write_text("{}", encoding="utf-8")  # put there by someone else
    reason = judge_call(project, "Write", {"file_path": VERDICT})
    assert reason and "existe déjà" in reason


@pytest.mark.parametrize(
    ("tool", "tool_input"),
    [
        ("Bash", {"command": "echo hi > x.txt"}),  # finding 6
        ("PowerShell", {"command": "Get-Date"}),
        ("Agent", {"subagent_type": "general-purpose", "prompt": "x"}),
        ("Task", {"subagent_type": "juge-evals", "prompt": "x"}),
        ("Edit", {"file_path": VERDICT}),
        ("MultiEdit", {"file_path": VERDICT}),
        ("NotebookEdit", {"notebook_path": VERDICT}),
        ("Glob", {"pattern": "**/*"}),
        ("Grep", {"pattern": "x"}),
        ("WebFetch", {"url": "https://example.org"}),
        ("mcp__x__write", {"path": "x"}),
        ("Read", {"file_path": f"{BENCH}/verdicts/j02.json"}),  # nothing but its judge file
        ("Read", {"file_path": f"{BENCH}/anonymes.json"}),
        ("Read", {"file_path": "domain_packs/generaliste/evals/golden.jsonl"}),
        ("Read", {"pattern": "x"}),
        ("Write", {"file_path": "x.txt"}),  # nowhere but its verdict
        ("Write", {"file_path": f"{BENCH}/reponses/cas.json"}),
        ("Write", {"file_path": f"{BENCH}/verdicts/notes.json"}),
        ("Write", {"file_path": "var/evals/claude-code/20990101-abcdef/verdicts/j01.json"}),
        ("Write", {"file_path": "/elsewhere/var/evals/claude-code/x/verdicts/j01.json"}),
    ],
)
def test_the_judge_has_no_other_tool_nor_path(
    project: Path, tool: str, tool_input: dict[str, Any]
) -> None:
    assert judge_call(project, "Read", {"file_path": JUDGE_FILE}) is None
    reason = judge_call(project, tool, tool_input)
    assert reason and "B366" in reason


def test_the_judge_never_writes_through_a_link(project: Path) -> None:
    assert judge_call(project, "Read", {"file_path": JUDGE_FILE}) is None
    elsewhere = project / "ailleurs"
    elsewhere.mkdir()
    shutil.rmtree(project / BENCH / "verdicts")
    _link(project / BENCH / "verdicts", elsewhere)  # the verdicts would land outside the bench
    assert judge_call(project, "Write", {"file_path": str(project / VERDICT)})


def test_the_judge_never_names_its_files_through_a_link(project: Path) -> None:
    _link(project / BENCH / "raccourci", project / BENCH)
    via = str(project / BENCH / "raccourci" / "juge" / "j01.md")
    assert judge_call(project, "Read", {"file_path": via})
    assert judge_call(project, "Read", {"file_path": str(project / JUDGE_FILE)}) is None
    shortcut = str(project / BENCH / "raccourci" / "verdicts" / "j01.json")
    assert judge_call(project, "Write", {"file_path": shortcut})
    assert judge_call(project, "Write", {"file_path": f"{BENCH}/x/../verdicts/j01.json"}) is None


# --- journal of each verdict (PostToolUse) --------------------------------------------------------


def test_the_journal_holds_what_the_judge_sent_not_the_file(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """B366, finding 5: a file changed between the Write and the hook is not journaled."""
    assert read_then_write(project) is None
    (project / VERDICT).write_text('{"forge": 1}', encoding="utf-8")
    data = post(VERDICT, str(project), '{"vrai": 1}', **JUDGE)
    with pytest.raises(SystemExit) as stopped:
        hook.record(data, data["tool_input"], str(project))
    assert stopped.value.code == 2 and "ne contient pas" in capsys.readouterr().err
    assert ccj.journaled_verdicts(journal_of(project), RUN) == {}
    written(project, "j01", '{"vrai": 1}\r\n')  # line endings as the file system keeps them
    assert ccj.journaled_verdicts(journal_of(project), RUN) == {
        "j01": [ccj.sha256('{"vrai": 1}\n')]
    }


def test_an_unbound_or_second_verdict_is_never_journaled(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):  # no reading: never bound
        written(project, "j01", "{}")
    assert "n'a pas lu" in capsys.readouterr().err
    (project / VERDICT).unlink()
    assert read_then_write(project) is None
    written(project, "j01", "{}")
    with pytest.raises(SystemExit):
        written(project, "j01", "{}")
    assert "déjà journalisé" in capsys.readouterr().err
    assert ccj.journaled_verdicts(journal_of(project), RUN) == {"j01": [ccj.sha256("{}")]}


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
    data = post(target, str(project), "{}", **agent) | {"tool_name": tool}
    before = journal_of(project).path.read_text(encoding="utf-8")
    hook.record(data, {"file_path": target, "content": "{}"}, str(project))
    hook.record(data, {"content": "x"}, str(project))  # no target: nothing to journal
    assert journal_of(project).path.read_text(encoding="utf-8") == before


def test_a_verdict_the_journal_misses_is_said(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert read_then_write(project) is None
    monkeypatch.setenv("CERVEAU_AUDIT_JOURNAL", str(project / "journal-dossier"))
    (project / "journal-dossier").mkdir()  # a folder: the journal cannot be read nor written
    with pytest.raises(SystemExit) as stopped:
        written(project, "j01", "{}")
    assert stopped.value.code == 2
    assert "non journalisé" in capsys.readouterr().err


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
    # The review of 01/12 (finding 2): spellings, links, short names, any run.
    f"cat var/evals//claude-code/{RUN}/verdict?/j01.json",
    f"cat var/evals/./claude-code/{RUN}/verdict?/j01.json",
    f"cat {BENCH}/ver?icts/j01.json",
    f"cp /tmp/x.json var/evals/./claude-code/{RUN}/verdict?/",
    f"cd var/evals//claude-code/{RUN}/verdict?",
    f"cd {BENCH}",
    f"ls {BENCH}",
    f"echo x > {JUDGE_FILE}",
    f"ln -s {ROOT}/{BENCH} /tmp/r",
    f"ln -s {ROOT}/var/evals /tmp/e",
    "cd var && ln -s evals/claude-code r",
    f"cmd /c mklink /D C:\\r {ROOT}\\var\\evals\\claude-code",
    "New-Item -ItemType SymbolicLink -Path r -Target var/evals/claude-code",
    "cp /tmp/forged.json /tmp/r/verdict?/j02.json",
    f"cd {BENCH} && cat $(echo ver)dicts/j01.json",
    f"cd {BENCH}; gc ('ver'+'dicts/j01.json')",
    f"type var\\evals\\CLAUDE~1\\{RUN}\\VERDIC~1\\j01.json",
    "cd var/evals; cd CLAUDE~1",
    "cat var/evals/claude-code/2026*/v*/j01.json",
    "cp a.json var/*/*/2099*/v*/j01.json",
    "rm -r var/*/*/*",
    "cp a.json var/**/j01.json",
    "cat var/evals/claude-code/*",
    "ls var/evals/claude-code/{a,b}",
    "ls var/evals/claude-code | xargs -I{} cat {}",
]


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
@pytest.mark.parametrize("command", SHELL_REFUSED)
def test_no_command_reaches_a_verdict(tool: str, command: str) -> None:
    _, reason = hook.decide(tool, {"command": command}, ROOT)
    assert reason and "B366" in reason, command


@pytest.mark.parametrize(
    "command", ["rm j01.json", "cat j01.json", "ls", "git log --format=%H -1", "make test"]
)
@pytest.mark.parametrize("inside", [f"{BENCH}/verdicts", BENCH, "var/evals/claude-code"])
def test_no_command_runs_inside_the_bench(command: str, inside: str) -> None:
    """B366, finding 1: from inside a run's folder every command is refused."""
    for cwd in (f"{ROOT}/{inside}", f"{ROOT}/{inside.replace('claude-code', 'CLAUDE-CODE')}"):
        assert hook.decide("Bash", {"command": command}, cwd)[1], (command, cwd)


def test_a_link_already_made_is_followed(project: Path) -> None:
    _link(project / "raccourci", project / BENCH)
    for command in ("cat raccourci/juge/j01.md", "cat raccourci/ve?dicts/j01.json"):
        assert hook.decide("Bash", {"command": command}, str(project))[1], command
    assert hook.decide("Bash", {"command": "ls"}, str(project / "raccourci"))[1]


@pytest.mark.parametrize(
    "command",
    [
        f"uv run cerveau evals noter {RUN}",
        f"uv run cerveau evals preparer-juge {RUN}",
        "ls var/evals/claude-code",
        "uv run pytest tests/hooks/test_hook_verdicts.py",
        'git commit -m "fix: journal each verdict"',
        "git show HEAD~1",
        "git log --format=%H -- .claude/skills/evals-claude-code",
        "ls .claude/skills/evals-claude-code/{a,b}",
        "cat docs/verdict-notes.md",
        'python -c "print(1 + 1)"',
        "echo $HOME",
        "ls ~/Documents",
        "ls *",
        "make test",
        "ln -s ../docs docs-lien",
    ],
)
def test_ordinary_commands_pass(command: str) -> None:
    assert hook.decide("Bash", {"command": command}, ROOT) == (command, None)


@pytest.mark.parametrize(
    "command", ["cat docs/verdicts.md", "git commit -m 'fix: refuse writes under verdicts/'"]
)
def test_known_false_positives_stay_refused(command: str) -> None:
    """Strict on purpose (review of 01/12): any text with `verdicts/` or `/verdicts`."""
    assert hook.decide("Bash", {"command": command}, ROOT)[1]


def test_a_checkout_under_a_folder_named_like_the_bench_works(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "evals" / "claude-code" / "depot"
    root.mkdir(parents=True)
    monkeypatch.setattr(hook.c, "ROOT", root)
    assert hook.decide("Bash", {"command": "echo $(date)"}, str(root))[1] is None
    assert hook.decide("Bash", {"command": f"cat {VERDICT}"}, str(root))[1]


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
    ("name", "value"),
    [("CLAUDE_CODE_SUBAGENT_MODEL_FORCE", "1"), ("CLAUDE_CODE_SUBAGENT_MODEL", "haiku")],
)
def test_the_judge_is_never_launched_under_a_model_variable(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    """B366, finding 7: CLAUDE_CODE_SUBAGENT_MODEL_FORCE overrides the agent file's model."""
    monkeypatch.setenv(name, value)
    _, reason = hook.decide("Agent", {"subagent_type": "juge-evals", "prompt": "x"}, ROOT)
    assert reason and name in reason
    assert hook.decide("Agent", {"subagent_type": "Explore", "prompt": "x"}, ROOT)[1] is None
    monkeypatch.setenv(name, " ")
    assert hook.decide("Agent", {"subagent_type": "juge-evals", "prompt": "x"}, ROOT)[1] is None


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


def test_end_to_end_a_judge_from_read_to_journal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A copy of the hooks under a temporary project root: the run lies outside the checkout.
    hooks = tmp_path / ".claude" / "hooks"
    hooks.mkdir(parents=True)
    for name in ("_common.py", "guard_verdicts.py"):
        shutil.copy(HOOKS_DIR / name, hooks / name)
    prepare(tmp_path, RUN)
    monkeypatch.setenv("PYTHONPATH", ROOT)
    journal = tmp_path / "audit" / "journal.jsonl"

    def run(data: dict[str, Any]) -> int:
        result = run_hook("guard_verdicts", data | {"cwd": str(tmp_path)}, journal, hooks_dir=hooks)
        return result.returncode

    assert run(payload("Write", {"file_path": VERDICT, "content": "{}\n"}, **JUDGE)) == 2
    assert run(payload("Read", {"file_path": JUDGE_FILE}, **JUDGE)) == 0
    assert run(payload("Bash", {"command": "echo hi > x.txt"}, **JUDGE)) == 2
    assert run(payload("Write", {"file_path": VERDICT, "content": "{}\n"}, **JUDGE)) == 0
    (tmp_path / VERDICT).write_text("{}\n", encoding="utf-8")
    assert run(post(VERDICT, str(tmp_path), "{}\n", **JUDGE)) == 0
    assert ccj.journaled_verdicts(AuditJournal(journal), RUN) == {"j01": [ccj.sha256("{}\n")]}
    assert run(payload("Read", {"file_path": "README.md"})) == 0  # the session, any tool
    odd = payload("Write", {"file_path": "x.txt"}) | {"cwd": 5}
    assert run_hook("guard_verdicts", odd, journal, hooks_dir=hooks).returncode == 2


@pytest.mark.parametrize("stdin", ["not json", "[1, 2]", "", '{"tool_input": "x"}'])
def test_unreadable_input_fails_closed(tmp_path: Path, stdin: str) -> None:
    result = run_hook("guard_verdicts", stdin, tmp_path / "journal.jsonl")
    assert result.returncode == 2 and "BLOQUÉ" in result.stderr


# --- settings and names ---------------------------------------------------------------------------


def _entries(settings: dict[str, Any], event: str) -> list[dict[str, Any]]:
    return [e for e in settings["hooks"][event] if "guard_verdicts.py" in json.dumps(e["hooks"])]


def test_settings_route_every_tool_to_the_guard() -> None:
    settings = json.loads((REPO_ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    [pre] = _entries(settings, "PreToolUse")
    # `*`: every tool, MCP included, so that the judge has nothing but Read and its Write.
    assert pre["matcher"] == "*"
    [post_entry] = _entries(settings, "PostToolUse")
    assert post_entry["matcher"] == "Write"
    for entry in (pre, post_entry):
        [command] = entry["hooks"]
        assert command["command"] == "python" and command["onFailure"] == "block"
        assert command["args"] == ["${CLAUDE_PROJECT_DIR}/.claude/hooks/guard_verdicts.py"]
    others = [e for e in settings["hooks"]["PreToolUse"] if e is not pre]
    # protect_paths, guard_shell and guard_mcp stay as they were; guard_bridge joined (B360)
    assert [Path(e["hooks"][0]["args"][0]).name for e in others] == [
        "protect_paths.py",
        "guard_shell.py",
        "guard_mcp.py",
        "guard_bridge.py",
    ]
    assert all(len(e["hooks"]) == 1 and e["hooks"][0]["onFailure"] == "block" for e in others)


def test_the_hook_and_the_bench_name_the_same_things() -> None:
    assert hook.JUDGE == ccj.JUDGE_AGENT_NAME
    assert ccj.BENCH_DIR.as_posix() == hook.BENCH and hook.VERDICTS == ccj.VERDICTS_DIR
    agent = (REPO_ROOT / ".claude" / "agents" / f"{hook.JUDGE}.md").read_text(encoding="utf-8")
    assert f"\nname: {hook.JUDGE}\n" in agent and "\nmodel: sonnet\n" in agent
    assert "tools: Read, Write\n" in agent  # what the hook leaves to the judge
    run, label = hook.verdict_file(VERDICT, ROOT) or ("", "")
    assert ccj.RUN_ID.fullmatch(run) and ccj.VERDICT_FILE.fullmatch(f"{label}.json")

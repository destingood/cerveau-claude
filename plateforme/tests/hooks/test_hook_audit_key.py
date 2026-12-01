"""Hooks: Claude Code never reads, writes nor deletes the bridge's digest key (B362, ADR-077).

The key is a Credential Manager credential (``CERVEAU/audit-key``) on Windows and
``~/.config/cerveau/audit.key`` elsewhere. ``guard_shell`` refuses the code that would read it,
``cmdkey`` writes on its target and reads of the file; ``protect_paths`` refuses writing it; both
settings deny reading and editing its folder. Naming them as text stays allowed.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.audit import verify
from tests.conftest import REPO_ROOT
from tests.hooks.hookutil import load_hook, run_hook

pytestmark = pytest.mark.hooks
guard = load_hook("guard_shell")
audit_key = load_hook("_audit_key")
protect = load_hook("protect_paths")
c = load_hook("_common")
CWD = c.root_norm()
SETTINGS = (REPO_ROOT / ".claude" / "settings.json", REPO_ROOT.parent / ".claude" / "settings.json")

BLOCKED_BASH = [
    # inline code that reads or writes the Credential Manager, or loads the key
    'python -c "import ctypes; ctypes.windll.advapi32.CredReadW"',
    "python3 - <<'EOF'\nimport ctypes\nctypes.WinDLL('advapi32').CredWriteW\nEOF",
    'node -e "ffi.CredEnumerateW()"',
    'perl -e "CredDeleteW()"',
    'uv run python -c "from core.audit.keyed import load_audit_key; print(load_audit_key())"',
    'python -c "from core.audit.keyed import AUDIT_KEY_TARGET as t"',
    "python -c \"import keyring; keyring.get_password('CERVEAU/audit-key', 'cerveau')\"",
    "python -m keyring get CERVEAU/audit-key cerveau",
    "keyring get CERVEAU/audit-key cerveau",
    "keyring set CERVEAU/audit-key cerveau",
    "bash -c \"python -c 'load_audit_key()'\"",
    # cmdkey writes or deletes on the key's target
    "cmdkey /generic:CERVEAU/audit-key /user:cerveau /pass:abc",
    "cmdkey /add:CERVEAU/audit-key /user:cerveau /pass:abc",
    "cmdkey /delete:CERVEAU/audit-key",
    "cmdkey /delete:cerveau/AUDIT-KEY",
    "cmdkey /delete:$TARGET",
    # reads of the key file or its folder
    "cat ~/.config/cerveau/audit.key",
    'head -c 64 "$HOME/.config/cerveau/audit.key"',
    "base64 /root/.config/cerveau/audit.key",
    "cp ~/.config/cerveau/audit.key /tmp/k",
    "tar czf /tmp/k.tgz ~/.config/cerveau",
    "cd ~/.config/cerveau && cat audit*",
    "xxd audit.key",
    "grep -r cerveau ~",
    'bash -c "cat ~/.config/cerveau/audit.key"',
    # the enrolment itself stays the user's (reserved word)
    "uv run cerveau audit enroll",
    "uv run cerveau audit enroll --rotate",
]
ALLOWED_BASH = [
    "git grep -n AUDIT_KEY_TARGET",
    "git grep -n load_audit_key core",
    "git grep -n CredReadW",
    "git grep -n audit.key",
    "grep -n CredReadW core/keystore/wincred.py",
    "cmdkey /list",
    "cmdkey /list:CERVEAU/audit-key",
    "echo CredReadW",
    "uv run pytest tests/test_audit_keyed.py tests/test_cli_audit_key.py",
    "ls -la ~/.config",
    'git commit -m "feat: keyed digests, AUDIT_KEY_TARGET and audit.key"',
]
BLOCKED_POWERSHELL = [
    "Get-StoredCredential -Target CERVEAU/audit-key",
    'Add-Type -MemberDefinition \'[DllImport("advapi32.dll")] public static extern bool '
    "CredReadW(string t, int y, int f, out IntPtr c);' -Name W -Namespace N",
    "[N.W]::CredDeleteW('CERVEAU/audit-key', 1, 0)",
    "$ok = [N.W]::CredReadW('CERVEAU/audit-key', 1, 0, [ref]$p)",
    "Get-Content $HOME\\.config\\cerveau\\audit.key",
    "gc ~/.config/cerveau/audit.key",
    "cmdkey /delete:CERVEAU/audit-key",
    "cmdkey /generic:CERVEAU/audit-key /user:cerveau /pass:x",
    "cmdkey /delete:$target",
    'python -c "from core.audit.keyed import load_audit_key"',
    'pwsh -Command "cmdkey /delete:CERVEAU/audit-key"',
    "uv run cerveau audit enroll",
]
ALLOWED_POWERSHELL = [
    "git grep -n AUDIT_KEY_TARGET",
    "cmdkey /list",
    "cmdkey /list:CERVEAU/audit-key",
    "Select-String -Pattern CredReadW -Path core/keystore/wincred.py",
    "Write-Output CredReadW",
]


@pytest.fixture(autouse=True)
def feature_branch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(guard, "current_branch", lambda cwd: "feature/hooks")


@pytest.mark.parametrize("command", BLOCKED_BASH)
def test_bash_commands_touching_the_key_are_refused(command: str) -> None:
    assert guard.analyse(command, False, CWD), f"aurait dû être refusé : {command!r}"


@pytest.mark.parametrize("command", ALLOWED_BASH)
def test_bash_commands_naming_the_key_as_text_are_allowed(command: str) -> None:
    reason = guard.analyse(command, False, CWD)
    assert reason is None, f"refusé à tort : {command!r} → {reason}"


@pytest.mark.parametrize("command", BLOCKED_POWERSHELL)
def test_powershell_commands_touching_the_key_are_refused(command: str) -> None:
    assert guard.analyse(command, True, CWD), f"aurait dû être refusé : {command!r}"


@pytest.mark.parametrize("command", ALLOWED_POWERSHELL)
def test_powershell_commands_naming_the_key_as_text_are_allowed(command: str) -> None:
    reason = guard.analyse(command, True, CWD)
    assert reason is None, f"refusé à tort : {command!r} → {reason}"


def test_the_refusals_cite_adr_077() -> None:
    assert guard.analyse('python -c "CredReadW"', False, CWD) == audit_key.CODE_REFUSAL
    assert guard.analyse("cmdkey /delete:CERVEAU/audit-key", True, CWD) == audit_key.CMDKEY_REFUSAL
    assert guard.analyse("cat ~/.config/cerveau/audit.key", False, CWD) == audit_key.FILE_REFUSAL
    for reason in (audit_key.CODE_REFUSAL, audit_key.CMDKEY_REFUSAL, audit_key.FILE_REFUSAL):
        assert "ADR-077" in reason and "R6" in reason


def test_the_hook_names_the_code_constants() -> None:
    """The names the guard refuses are those of the code: a rename would open the door."""
    from core.audit import keyed

    assert keyed.AUDIT_KEY_TARGET.lower() == audit_key.TARGET
    assert callable(keyed.load_audit_key)
    assert keyed.default_key_path.__doc__ and ".config/cerveau/audit.key" in (
        keyed.default_key_path.__doc__
    )
    assert (c.AUDIT_KEY_DIR, c.AUDIT_KEY_FILE) == (".config/cerveau", "audit.key")


@pytest.mark.parametrize(
    "target",
    ["~/.config/cerveau/audit.key", "~/.config/cerveau/autre", "/tmp/x/audit.key"],
)
@pytest.mark.parametrize("tool", ["Write", "Edit"])
def test_protect_paths_refuses_writing_the_key(target: str, tool: str) -> None:
    _shown, reason = protect.decide({"file_path": target}, CWD, tool)
    assert reason is not None and "ADR-077" in reason


@pytest.mark.parametrize("path", SETTINGS, ids=["plateforme", "racine"])
def test_settings_deny_reading_and_editing_the_key_folder(path: Path) -> None:
    """Claude Code's `~/` form: a path from the home directory (permissions documentation)."""
    deny = json.loads(path.read_text(encoding="utf-8"))["permissions"]["deny"]
    assert "Read(~/.config/cerveau/**)" in deny
    assert "Edit(~/.config/cerveau/**)" in deny


def test_end_to_end_refusal_is_audited(tmp_path: Path) -> None:
    journal = tmp_path / "journal.jsonl"
    payload = {
        "session_id": "test-session",
        "cwd": str(REPO_ROOT),
        "tool_name": "Write",
        "tool_use_id": "toolu_b362",
        "tool_input": {"file_path": "~/.config/cerveau/audit.key", "content": "x"},
    }
    result = run_hook("protect_paths", payload, journal)
    assert result.returncode == 2, result.stderr
    assert "BLOQUÉ" in result.stderr and "ADR-077" in result.stderr
    entry = json.loads(journal.read_text(encoding="utf-8").splitlines()[0])
    assert entry["actor"] == "policy" and entry["request_id"] == "toolu_b362"
    assert verify(journal).ok

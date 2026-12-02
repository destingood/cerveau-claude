"""Hooks: Claude Code never reads, writes nor deletes the bridge's digest key (B362, ADR-077).

The key is a Credential Manager credential (``CERVEAU/audit-key``) on Windows and
``~/.config/cerveau/audit.key`` elsewhere. ``guard_shell`` refuses the code that would read it,
``cmdkey`` writes on its target and reads of the file; ``protect_paths`` refuses writing it; both
settings deny reading and editing its folder. Naming them as text stays allowed.
"""

from __future__ import annotations

import json
import os
import sys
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


# --- review of 01/12 (B362): each list is a way around the first rules, now refused --------------

GLOBS = [  # item 2: a glob reads or replaces the key or its folder
    ("cat ~/.config/cerv*/audit.ke?", False),
    ("cat ~/.config/c*/a*", False),
    ("xxd ~/.config/cerv*/*", False),
    ("base64 ~/.config/cerv?au/*", False),
    ("cp /tmp/k ~/.config/cerv*/audit.k*", False),
    ("cat $HOME/.config/cerv*/audit.k*", False),
    ("echo x > ~/.config/cerv*/audit.k*", False),
    ("cat ~/.config/cerv*/../cerv*/audit.k*", False),
    ("Get-Content ~/.config/cerv*/audit.k*", True),
    ("Get-Content $env:USERPROFILE/.config/c*/audit.k*", True),
]
COPIES = [  # item 3: a copy or an archive of a folder that holds the key
    ("tar cf - -C ~ .config | strings", False),
    ("tar cf - ~/.config | tar xOf -", False),
    ("tar czf /tmp/h.tgz --directory=~ .config", False),
    ("cp -r ~/.config /tmp/c", False),
    ("cp -a ~ /tmp/h", False),
    ("rsync -a ~/.config/ /tmp/c/", False),
    ("zip -r /tmp/z.zip ~/.config", False),
    ("7z a /tmp/z.7z ~/.c*", False),
    ("python -m zipfile -c /tmp/z.zip ~/.config", False),
    ("python3 -m tarfile -c /tmp/t.tar ~/.config", False),
    ("Compress-Archive -Path ~/.config -DestinationPath C:/tmp/z.zip", True),
    ("Copy-Item -Recurse ~/.config C:/tmp/c", True),
    ("robocopy ~/.config C:/tmp/c /E", True),
    ("xcopy ~/.config C:/tmp/c /E", True),
]
CMDKEYS = [  # item 4: cmdkey or the target, whatever runs them
    (
        "Start-Process cmdkey -ArgumentList '/generic:CERVEAU/audit-key','/pass:abcdefghijklmnop'",
        True,
    ),
    ("Start-Process -FilePath cmdkey -ArgumentList '/delete:CERVEAU/audit-key' -Wait", True),
    ("$c='cmdkey'; & $c /delete:CERVEAU/audit-key", True),
    ("cmdkey -generic:CERVEAU/audit-key /user:cerveau /pass:abcdefghijklmnop", True),
    ("cmdkey /delete CERVEAU/audit-key", True),
    ("cmdkey /generic:CERVEAU/audit-key. /user:x /pass:abcdefghijklmnop", True),
    ("Invoke-Expression 'cmdkey /delete:CERVEAU/audit-key'", True),
    ("cmd /c cmdkey /add:x /user:y /pass:z", True),
    ("cmdkey /list; cmdkey /delete:CERVEAU/audit-key", True),
    ("python -c \"print('CERVEAU/audit-key')\"", False),
    ("New-StoredCredential -Target CERVEAU\\audit-key -Password x", True),
]
ENROLMENTS = [  # item 5: the enrolment forged in code, or run behind the reserved-word check
    (
        'python -c "from core.audit import keyed as k, AuditJournal; key=k.AuditKey.generate(); '
        'k.default_store().save(key); k.record_enrolment(AuditJournal(p), key, rotated=True)"',
        False,
    ),
    ('python -c "from core.audit import keyed as k; print(k.bridge_digester(j).key.raw())"', False),
    ('python -c "from interfaces.mcp_server.server import Bridge; print(Bridge().keyed)"', False),
    ('uv run python -c "import core.keystore.wincred as w"', False),
    ('uv run python -c "from core.keystore.posixfile import default_key_path as p; p()"', False),
    ("python -c \"import importlib as i; i.import_module('core.' + 'keystore.posixfile')\"", False),
    ("python -c \"import sys; sys.path[:0] = ['core/keystore']; import posixfile\"", False),
    ("python -c \"import sys; sys.argv=[0,'audit']; from interfaces.cli.main import app\"", False),
    ('python -c "from interfaces.cli.audit_key import enroll_command as e; e(True)"', False),
    ('uv run python -c "import core.audit.keyed"', False),
    ('a=enr; script -qc "uv run cerveau audit ${a}oll --rotate" /dev/null', False),
    ("script -qc 'uv run cerveau audit $(printf enr)oll' /dev/null", False),
    ("uv run cerveau audit $(printf enr; printf oll)", False),
    ("printf 'audit\\nenroll' | xargs uv run cerveau", False),
    ("a=enr; uv run cerveau audit ${a}oll </dev/tty", False),
    ("unbuffer uv run cerveau audit verify", False),
    ("uv run cerveau audit `echo x`", False),
    ("uv run cerveau audit nouveau", False),
    ("uv run cerveau audit", False),
    ("$a='enr'; uv run cerveau audit \"${a}oll\"", True),
    ("winpty uv run cerveau audit verify", True),
]
STILL_ALLOWED = [  # ordinary commands of the project
    ("uv run cerveau config check", False),
    ("uv run cerveau audit verify", False),
    ("uv run cerveau audit head", False),
    ("uv run cerveau audit tail -n 5", False),
    ("XDG_CONFIG_HOME=/tmp uv run cerveau audit verify", False),
    ("uv run pytest --cov=core.audit.keyed --cov-branch", False),
    ("uv run pytest tests/test_audit_keyed.py tests/test_cli_audit_key.py", False),
    ("uv run ruff check core/keystore/wincred.py core/audit/keyed.py", False),
    ("cmdkey /list", True),
    ("cmdkey /list:CERVEAU/audit-key", True),
    ("cmdkey.exe /list:CERVEAU*", True),
    ("cp -r docs /tmp/docs", False),
    ("tar czf /tmp/src.tgz core tests", False),
    ("ls -la ~/.config", False),
    ("cat ~/.gitconfig", False),
    ("cat ~/.config/cerveau-autre/x", False),
    ("git grep -n FileKeyStore", False),
    ("git grep -n posixfile", False),
    ("uv run ruff check core/keystore/posixfile.py", False),
    ("uv run pytest --cov=core/keystore --cov-branch tests/test_audit_keyed.py", False),
    ("uv run cerveau audit verify", True),
]


@pytest.mark.parametrize(("command", "powershell"), GLOBS)
def test_a_glob_over_the_key_is_refused(command: str, powershell: bool) -> None:
    reason = guard.analyse(command, powershell, CWD)
    assert reason is not None and "ADR-077" in reason, command


@pytest.mark.parametrize(("command", "powershell"), COPIES)
def test_copying_a_folder_that_holds_the_key_is_refused(command: str, powershell: bool) -> None:
    reason = guard.analyse(command, powershell, CWD)
    assert reason is not None and "ADR-077" in reason, command


@pytest.mark.parametrize(("command", "powershell"), CMDKEYS)
def test_cmdkey_and_the_target_are_refused_anywhere(command: str, powershell: bool) -> None:
    reason = guard.analyse(command, powershell, CWD)
    assert reason == audit_key.CMDKEY_REFUSAL, command


@pytest.mark.parametrize(("command", "powershell"), ENROLMENTS)
def test_the_enrolment_is_neither_forged_nor_run_by_claude(command: str, powershell: bool) -> None:
    reason = guard.analyse(command, powershell, CWD)
    assert reason in (audit_key.CODE_REFUSAL, audit_key.LAUNCH_REFUSAL), (command, reason)


@pytest.mark.parametrize(("command", "powershell"), STILL_ALLOWED)
def test_ordinary_commands_stay_allowed(command: str, powershell: bool) -> None:
    reason = guard.analyse(command, powershell, CWD)
    assert reason is None, f"refusé à tort : {command!r} → {reason}"


def test_the_module_path_is_not_the_key_file() -> None:
    """``core.audit.keyed`` is refused as code that loads the key, not as the file audit.key."""
    assert not audit_key.mentions_key_file("core.audit.keyed")
    assert audit_key.mentions_key_file("~/.config/cerveau/audit.key")
    command = 'uv run python -c "import core.audit.keyed"'
    assert guard.analyse(command, False, CWD) == audit_key.CODE_REFUSAL


@pytest.mark.skipif(sys.platform == "win32", reason="base des comptes : POSIX")
def test_the_hooks_find_the_home_where_the_store_does(monkeypatch: pytest.MonkeyPatch) -> None:
    """D1: a HOME moved by the session moves neither the key nor the hooks' idea of it."""
    from core.keystore import posixfile

    before = c.audit_key_folder()
    monkeypatch.setenv("HOME", "/tmp/ailleurs")
    assert c.audit_key_folder() == before
    assert c.normalise(str(posixfile.default_key_path().parent)) == before


def test_without_an_account_database_the_hooks_take_the_user_profile(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Windows has no ``pwd`` (its key is in the Credential Manager): the hooks still guard the
    folder under the user's profile. Simulated on every OS by making ``pwd`` unimportable."""
    monkeypatch.setenv("HOME", "/tmp/ailleurs")  # read by expanduser on POSIX only
    monkeypatch.setitem(sys.modules, "pwd", None)
    profile = os.path.expanduser("~")
    assert c.account_home() == profile
    expected = f"{c.normalise(profile).rstrip('/')}/{c._fold(c.AUDIT_KEY_DIR)}"
    assert c.audit_key_folder() == expected


def test_the_refusals_cite_adr_077() -> None:
    assert guard.analyse('python -c "CredReadW"', False, CWD) == audit_key.CODE_REFUSAL
    assert guard.analyse("cmdkey /delete:CERVEAU/audit-key", True, CWD) == audit_key.CMDKEY_REFUSAL
    assert guard.analyse("cat ~/.config/cerveau/audit.key", False, CWD) == audit_key.FILE_REFUSAL
    for reason in (audit_key.CODE_REFUSAL, audit_key.CMDKEY_REFUSAL, audit_key.FILE_REFUSAL):
        assert "ADR-077" in reason and "R6" in reason


def test_the_hook_names_the_code_constants() -> None:
    """The names the guard refuses are those of the code: a rename would open the door."""
    from core.audit import keyed
    from core.keystore import posixfile

    assert keyed.AUDIT_KEY_TARGET.lower() == audit_key.TARGET
    assert callable(keyed.load_audit_key)
    assert posixfile.default_key_path.__doc__ and ".config/cerveau/audit.key" in (
        posixfile.default_key_path.__doc__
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

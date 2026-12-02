"""ADR-078: Claude Code never reads nor edits the job profile and its documents under var/emploi/.

The profile holds the user's identity: the tools mediate it, the user reads their own files. The
deny rules are the only settings change of the emploi pack, and they only tighten.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.hooks

# A rule starting with "/" is relative to the settings source; one starting with "//" is an
# absolute path from the filesystem root (permissions documentation). The second form, with a
# leading "**", also covers a copy of the project elsewhere: a git worktree, a session in another
# checkout (review of PR1).
SETTINGS = {
    REPO_ROOT / ".claude" / "settings.json": ("/var/emploi/**", "//**/var/emploi/**"),
    REPO_ROOT.parent / ".claude" / "settings.json": (
        "/plateforme/var/emploi/**",
        "//**/plateforme/var/emploi/**",
    ),
}


@pytest.mark.parametrize(("path", "folders"), SETTINGS.items(), ids=["plateforme", "racine"])
def test_settings_deny_reading_and_editing_var_emploi(path: Path, folders: tuple[str, ...]) -> None:
    permissions = json.loads(path.read_text(encoding="utf-8"))["permissions"]
    for folder in folders:
        assert f"Read({folder})" in permissions["deny"]
        assert f"Edit({folder})" in permissions["deny"]
    assert not [rule for rule in permissions.get("allow", []) if "emploi" in rule]

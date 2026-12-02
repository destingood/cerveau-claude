"""ADR-078: Claude Code never reads nor edits the job profile and its documents under var/emploi/.

The profile holds the user's identity: the tools mediate it, the user reads their own files. The
two deny rules are the only settings change of the emploi pack, and they only tighten.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.hooks

# A rule starting with "/" is relative to the settings source (permissions documentation): the
# platform's project, or the repository root above it.
SETTINGS = {
    REPO_ROOT / ".claude" / "settings.json": "/var/emploi/**",
    REPO_ROOT.parent / ".claude" / "settings.json": "/plateforme/var/emploi/**",
}


@pytest.mark.parametrize(("path", "folder"), SETTINGS.items(), ids=["plateforme", "racine"])
def test_settings_deny_reading_and_editing_var_emploi(path: Path, folder: str) -> None:
    deny = json.loads(path.read_text(encoding="utf-8"))["permissions"]["deny"]
    assert f"Read({folder})" in deny
    assert f"Edit({folder})" in deny
    allow = json.loads(path.read_text(encoding="utf-8"))["permissions"].get("allow", [])
    assert not [rule for rule in allow if "emploi" in rule]

"""Hooks of B360 (ADR-076): regression tests from the second independent review of 02/12/2026.

Each test named « review2 » turns one of the review's probes into a test; each fails on the code
before its fix. The helpers and fixtures are those of ``test_hook_bridge.py``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from core.audit import AuditJournal
from core.verification.trace import tool_output
from tests.hooks.test_hook_bridge import (
    BRIDGE_VERIFY,
    DIGESTER,
    guard_answer,
    guard_bridge,
    hook_main,
    invoke,
    journal,
    keyed_journal,
    stop,
    tool_call,
)

pytestmark = pytest.mark.hooks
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

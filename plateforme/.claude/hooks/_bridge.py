"""Shared by the hooks of B360 (ADR-076): ``record_prompt``, ``guard_bridge``, ``guard_answer``.

They act only once the project's ``.mcp.json`` declares the bridge ``cerveau-plateforme``: until the
user plugs it in, they write nothing and refuse nothing. They journal through
``core.verification.user_said`` (stdlib only), never the text of a prompt or an answer, nor a number
in clear; the digests are keyed by the user's key (``core.audit.keyed``, ADR-077), loaded as the
bridge loads it: the stored key, if it is the one enrolled last in the journal.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import _common as c
from guard_mcp import project_servers

BRIDGE = "cerveau-plateforme"
BRIDGE_NAMES = frozenset({BRIDGE, BRIDGE.replace("-", "_")})
MCP_CONFIG = c.ROOT / ".mcp.json"


def use_core() -> None:
    """Make ``core`` importable: the hooks run before the project's virtualenv exists."""
    if str(c.ROOT) not in sys.path:
        sys.path.insert(0, str(c.ROOT))


def bridge_declared(config: Path | None = None) -> bool:
    """Whether ``.mcp.json`` declares the bridge; an unreadable file raises (the caller decides)."""
    return bool(BRIDGE_NAMES & project_servers(config or MCP_CONFIG))


def open_journal() -> Any:
    use_core()
    from core.audit.chain import AuditJournal, default_journal_path

    return AuditJournal(default_journal_path(c.ROOT))


def load_digester(journal: Any) -> Any:
    """The user's key, if it is the one enrolled last in ``journal``; else ``AuditKeyError``."""
    use_core()
    from core.audit import keyed

    return keyed.bridge_digester(journal)


def emit(output: dict[str, Any]) -> None:
    """The hook's JSON answer to Claude Code, on stdout."""
    if output:
        sys.stdout.write(json.dumps(output, ensure_ascii=False) + "\n")

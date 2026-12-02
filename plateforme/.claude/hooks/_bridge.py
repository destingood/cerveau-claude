"""Shared by the hooks of B360 (ADR-076): ``record_prompt``, ``guard_bridge``, ``guard_answer``.

They are registered in the usage folder only (``usage/.claude/settings.json``), the room where the
user asks the platform questions; a development session of the repository never runs them. There,
they always act: no file (``.mcp.json`` included) switches them off once the session has started.
They journal through ``core.verification.user_said`` (stdlib only), never the text of a prompt or
an answer, nor a number in clear; the digests and seals are keyed by the user's key
(``core.audit.keyed``, ADR-077): the stored key, if it is the one enrolled last in the journal.
"""

from __future__ import annotations

import json
import sys
from typing import Any

import _common as c


def use_core() -> None:
    """Make ``core`` importable: the hooks run before the project's virtualenv exists."""
    if str(c.ROOT) not in sys.path:
        sys.path.insert(0, str(c.ROOT))


def open_journal() -> Any:
    use_core()
    from core.audit.chain import AuditJournal, default_journal_path

    return AuditJournal(default_journal_path(c.ROOT), lock_timeout=c.LOCK_TIMEOUT)


def load_digester(journal: Any) -> Any:
    """The user's key, if it is the one enrolled last in ``journal``; else ``AuditKeyError``."""
    use_core()
    from core.verification.user_said import journal_digester

    return journal_digester(journal)


def emit(output: dict[str, Any]) -> None:
    """The hook's JSON answer to Claude Code, on stdout."""
    if output:
        sys.stdout.write(json.dumps(output, ensure_ascii=False) + "\n")

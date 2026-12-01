"""PreToolUse hook (B360, ADR-076): the bridge's handshake, and no self-started turn after it.

Once ``.mcp.json`` declares the bridge ``cerveau-plateforme``:

- A tool of the bridge must come from the project's configuration: ``mcp_server.source`` is
  ``project`` (Claude Code v2.1.274 or later; trust rests on ``source``, never on the name). The
  session's first bridge call is journaled (``pont_utilise``): from then on, the Stop hook
  ``guard_answer`` checks its answers. A ``verifier`` call is journaled before the bridge receives
  it: session, prompt, call and the keyed digest of the normalised draft. That entry is how the
  bridge learns whose messages prove the user's figures; it never sees the session otherwise, and
  the call's input is never rewritten (no ``updatedInput``). If the entry cannot be written, the
  call is refused.
- In a session that has used the bridge, the tools that make Claude Code start a turn by itself
  are refused: the ``UserPromptSubmit`` hook would record that turn's text, chosen by Claude, as
  the user's message (it carries no origin). Scheduled tasks and wake-ups (``CronCreate``,
  ``ScheduleWakeup``, MCP tools named like ``send_later``, ``create_trigger``, ``update_trigger``,
  ``fire_trigger``), background agents (``Agent`` or ``Task`` with ``run_in_background``) and
  messages to other sessions (``SendMessage``, MCP tools named like ``send_message``).

Fail-closed like the other guards: whatever cannot be decided is refused (code 2), and each refusal
is journaled (POLICY), by the tool name only.
"""

from __future__ import annotations

import re
from typing import Any

import _bridge as b
import _common as c

BRIDGE_TOOL = re.compile(r"^mcp__cerveau[-_]plateforme__(?P<tool>.+)$")
VERIFY = "verifier"
SELF_STARTING = frozenset({"CronCreate", "ScheduleWakeup", "SendMessage"})
AGENTS = frozenset({"Agent", "Task"})
_MCP_SELF_STARTING = re.compile(
    r"(?:^|_)(?:send_later|create_trigger|update_trigger|fire_trigger|send_message)$"
)
SOURCE_REFUSAL = (
    "outil du pont cerveau-plateforme d'une autre source que la configuration du projet "
    "(.mcp.json) ou sans mcp_server.source (Claude Code 2.1.274 au moins) : refusé (B360, ADR-076)"
)
HANDSHAKE_REFUSAL = (
    "entrée du journal d'audit impossible avant l'appel du pont ({cause}) : la vérification "
    "des chiffres ne serait pas prouvée, appel refusé (B360, ADR-076)"
)
SELF_START_REFUSAL = (
    "cette session a utilisé le pont cerveau-plateforme : un outil qui fait démarrer un tour par "
    "Claude Code lui-même (tâche planifiée, réveil, agent en arrière-plan, message à une autre "
    "session) est refusé, son texte serait pris pour un message de l'utilisateur (B360, ADR-076)"
)
UNKNOWN_SESSION = (
    "journal d'audit illisible ({cause}) : impossible de savoir si cette session a utilisé le "
    "pont, refus par précaution (B360)"
)


def self_starting(tool_name: str, tool_input: object) -> bool:
    """Whether this call would make Claude Code start a turn by itself later."""
    if tool_name in SELF_STARTING:
        return True
    if tool_name in AGENTS:
        return not isinstance(tool_input, dict) or bool(tool_input.get("run_in_background"))
    if tool_name.startswith("mcp__"):
        return _MCP_SELF_STARTING.search(tool_name.rsplit("__", 1)[-1]) is not None
    return False


def _bridge_call(hook_input: dict[str, Any], tool_name: str, tool: str) -> None:
    server = hook_input.get("mcp_server")
    if not isinstance(server, dict) or server.get("source") != "project":
        c.deny(hook_input, tool_name, SOURCE_REFUSAL)
    from core.verification import user_said as us

    try:
        session = us.session_id_of(hook_input.get("session_id"))
        journal = b.open_journal()
        if not us.bridge_used(journal, session):
            us.record_bridge_used(journal, session, hook_input.get("tool_use_id"))
        if tool == VERIFY:
            tool_input = hook_input.get("tool_input")
            draft = tool_input.get("brouillon") if isinstance(tool_input, dict) else None
            if not isinstance(draft, str):
                raise ValueError("brouillon absent")
            us.record_request(
                journal,
                b.load_digester(journal),
                session,
                hook_input.get("prompt_id"),
                hook_input.get("tool_use_id"),
                draft,
            )
    except Exception as exc:
        c.deny(hook_input, tool_name, HANDSHAKE_REFUSAL.format(cause=type(exc).__name__))


def main() -> None:
    hook_input = c.read_hook_input()
    tool_name = hook_input.get("tool_name")
    if not isinstance(tool_name, str) or not tool_name:
        raise ValueError("tool_name absent")
    bridge = BRIDGE_TOOL.match(tool_name)
    if bridge is None and not self_starting(tool_name, hook_input.get("tool_input")):
        return
    if not b.bridge_declared():
        return  # nothing plugged in: guard_mcp keeps refusing the bridge's tools
    b.use_core()
    if bridge is not None:
        _bridge_call(hook_input, tool_name, bridge.group("tool"))
        return
    from core.verification import user_said as us

    try:
        session = us.session_id_of(hook_input.get("session_id"))
        used = us.bridge_used(b.open_journal(), session)
    except Exception as exc:
        c.deny(hook_input, tool_name, UNKNOWN_SESSION.format(cause=type(exc).__name__))
    if used:
        c.deny(hook_input, tool_name, SELF_START_REFUSAL)


if __name__ == "__main__":
    c.run_fail_closed(main)

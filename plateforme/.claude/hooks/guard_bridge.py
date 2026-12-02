"""PreToolUse hook (B360, ADR-076): the bridge's handshake, and a closed room around it.

Registered in the usage folder only (``usage/.claude/settings.json``), where it always acts:

- A tool of the bridge ``cerveau-plateforme`` must come from the project's configuration:
  ``mcp_server.source`` is ``project`` (Claude Code v2.1.274 or later; trust rests on ``source``,
  never on the name). A ``verifier`` call is journaled before the bridge receives it, sealed:
  session, prompt (required), call and the keyed digest of the normalised draft. That entry is how
  the bridge learns whose messages prove the user's figures; the call's input is never rewritten
  (no ``updatedInput``). If the entry cannot be written, the call is refused. An ``appeler`` call
  of ``offres`` in ``lien`` mode is journaled the same way, by the keyed digest of its address in
  normal form (``core.verification.user_links``, ADR-080): that entry is how the bridge learns
  whose messages may hold the address; without it, or with an address that has no normal form,
  the call is refused.
- Any other MCP tool is refused: the room talks to the bridge only (the settings' ``dontAsk`` mode
  and deny rules say the same; this is defence in depth).
- The tools that make Claude Code start a turn by itself are refused, since ``UserPromptSubmit``
  would record that turn's text, chosen by Claude, as the user's message: ``CronCreate``,
  ``ScheduleWakeup``, ``SendMessage``, ``Agent`` and ``Task`` in any form (subagents run in the
  background by default), ``Monitor``, ``Workflow``, ``RemoteTrigger``, ``Bash`` or ``PowerShell``
  with ``run_in_background``, and MCP tools named like ``send_later``, ``create_trigger``,
  ``update_trigger``, ``fire_trigger``, ``send_message`` (``sendMessage``, ``send-message``),
  ``schedule_message``, ``create_session``, ``start_session``, ``hand_off_to_session``,
  ``watch_url`` or ``set_monitor``.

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
CALL = "appeler"
SELF_STARTING = frozenset(
    {"CronCreate", "ScheduleWakeup", "SendMessage", "Agent", "Task", "Monitor", "Workflow"}
    | {"RemoteTrigger"}
)
SHELLS = frozenset({"Bash", "PowerShell"})
_MCP_SELF_STARTING = re.compile(
    r"sendlater|createtrigger|updatetrigger|firetrigger|sendmessage|schedulemessage"
    r"|createsession|startsession|handofftosession|watchurl|setmonitor"
)
SOURCE_REFUSAL = (
    "outil du pont cerveau-plateforme d'une autre source que la configuration du projet "
    "(.mcp.json) ou sans mcp_server.source (Claude Code 2.1.274 au moins) : refusé (B360, ADR-076)"
)
HANDSHAKE_REFUSAL = (
    "entrée du journal d'audit impossible avant l'appel du pont ({cause}) : la vérification "
    "des chiffres ne serait pas prouvée, appel refusé (B360, ADR-076)"
)
LINK_REFUSAL = (
    "entrée du journal d'audit impossible avant la lecture d'un lien par offres ({cause}) : "
    "le pont ne saurait pas que l'utilisateur a donné cette adresse, appel refusé (ADR-080) ; "
    "coller le texte de l'offre à la place"
)
NOT_NORMAL_REFUSAL = (
    "adresse d'offre absente, ou hors de sa forme normale exacte, appel refusé (ADR-080) : "
    "schéma http ou https et hôte en minuscules, hôte ASCII, sans port par défaut (:80, :443), "
    "sans identifiants, sans espace ni ponctuation de fin de phrase ; chemin et requête tels que "
    "l'utilisateur les a écrits. Repasse l'adresse ainsi, ou coller le texte de l'offre"
)
SELF_START_REFUSAL = (
    "dossier d'usage du pont : un outil qui fait démarrer un tour par Claude Code lui-même (tâche "
    "planifiée, réveil, agent, surveillance, commande en arrière-plan, message à une autre "
    "session) est refusé, son texte serait pris pour un message de l'utilisateur (B360, ADR-076)"
)
OTHER_MCP_REFUSAL = (
    "dossier d'usage du pont : seul le serveur cerveau-plateforme est permis, cet outil MCP est "
    "refusé (B360, ADR-076)"
)


def self_starting(tool_name: str, tool_input: object) -> bool:
    """Whether this call would, or could, make Claude Code start a turn by itself later."""
    if tool_name in SELF_STARTING:
        return True
    if tool_name in SHELLS:
        return not isinstance(tool_input, dict) or tool_input.get("run_in_background") not in (
            None,
            False,
        )
    if tool_name.startswith("mcp__"):
        name = re.sub(r"[-_]", "", tool_name.rsplit("__", 1)[-1].lower())
        return _MCP_SELF_STARTING.search(name) is not None
    return False


def _link_call(hook_input: dict[str, Any], tool_name: str) -> None:
    """An ``appeler`` of ``offres`` in ``lien`` mode: its handshake, or a refusal (ADR-080)."""
    b.use_core()
    from core.verification.links import exact_link, link_call

    tool_input = hook_input.get("tool_input")
    if not isinstance(tool_input, dict):
        return  # no call of offres the bridge would run: its schema refuses it
    url = link_call(tool_input.get("outil"), tool_input.get("arguments"))
    if url is None:
        return
    if exact_link(url) is None:  # the rule, never the address: a refusal is journaled
        c.deny(hook_input, tool_name, NOT_NORMAL_REFUSAL)
    from core.verification import user_said as us
    from core.verification.user_links import record_link_request

    try:
        session = us.session_id_of(hook_input.get("session_id"))
        journal = b.open_journal()
        digester = b.load_digester(journal)
        record_link_request(
            journal,
            digester,
            session,
            hook_input.get("prompt_id"),
            hook_input.get("tool_use_id"),
            url,
        )
    except Exception as exc:
        c.deny(hook_input, tool_name, LINK_REFUSAL.format(cause=type(exc).__name__))


def _bridge_call(hook_input: dict[str, Any], tool_name: str, tool: str) -> None:
    server = hook_input.get("mcp_server")
    if not isinstance(server, dict) or server.get("source") != "project":
        c.deny(hook_input, tool_name, SOURCE_REFUSAL)
    if tool == CALL:
        _link_call(hook_input, tool_name)
        return
    if tool != VERIFY:
        return
    b.use_core()
    from core.verification import user_said as us

    try:
        session = us.session_id_of(hook_input.get("session_id"))
        prompt_id = us.prompt_id_of(hook_input.get("prompt_id"))
        tool_input = hook_input.get("tool_input")
        draft = tool_input.get("brouillon") if isinstance(tool_input, dict) else None
        if not isinstance(draft, str):
            raise ValueError("brouillon absent")
        journal = b.open_journal()
        digester = b.load_digester(journal)
        us.record_request(
            journal, digester, session, prompt_id, hook_input.get("tool_use_id"), draft
        )
    except Exception as exc:
        c.deny(hook_input, tool_name, HANDSHAKE_REFUSAL.format(cause=type(exc).__name__))


def main() -> None:
    hook_input = c.read_hook_input()
    tool_name = hook_input.get("tool_name")
    if not isinstance(tool_name, str) or not tool_name:
        raise ValueError("tool_name absent")
    bridge = BRIDGE_TOOL.match(tool_name)
    if bridge is not None:
        _bridge_call(hook_input, tool_name, bridge.group("tool"))
    elif self_starting(tool_name, hook_input.get("tool_input")):
        c.deny(hook_input, tool_name, SELF_START_REFUSAL)
    elif tool_name.startswith("mcp__"):
        c.deny(hook_input, tool_name, OTHER_MCP_REFUSAL)


if __name__ == "__main__":
    c.run_fail_closed(main)

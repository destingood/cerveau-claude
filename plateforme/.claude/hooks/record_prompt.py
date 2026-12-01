"""UserPromptSubmit hook (B360, ADR-076): the user's figures, proved by their own message.

Once ``.mcp.json`` declares the bridge, each prompt goes to the audit journal by its numbers and
dates only: keyed ``user-figure`` digests, a nonce each, their signs and counts
(``core.verification.user_said.record_prompt``). Neither the text nor a number is written or shown.
The bridge's ``verifier`` reads these entries for its session; nothing else proves a figure of the
user (``citations_utilisateur`` is gone).

Fail-open, by the user's decision of 01/12/2026: whatever goes wrong (no key, journal unwritable,
unreadable input), the prompt still reaches Claude, with a warning to the user (``systemMessage``).
A missing record only makes the bridge refuse the user's figures, never accept another one. The
settings give it no ``onFailure: block`` for the same reason.

In a session that has used the bridge, it reminds Claude (``additionalContext``) that a final
answer with figures goes to ``verifier`` first, and says when the previous answer ended unverified
(the Stop hook's 8-continuation cap, or an interrupt).

Claude Code also runs this hook on turns it starts itself (a scheduled task, ``/loop``, a background
agent reporting, a message from another session), without saying so: their text would be taken for
the user's. ``guard_bridge`` refuses the tools that start them in a session that used the bridge.
"""

from __future__ import annotations

import sys
from typing import Any

import _bridge as b
import _common as c

WARNING = (
    "CERVEAU (B360) : chiffres de ce message non enregistrés au journal ({cause}) ; le pont "
    "refusera de les tenir pour les vôtres."
)
REMINDER = (
    "Hook CERVEAU (B360) : cette session utilise le pont cerveau-plateforme. Avant de rendre une "
    "réponse qui cite un chiffre ou une date, passe ta réponse finale exacte à `verifier`, puis "
    "rends-la telle quelle ; un hook refuse de finir le tour sinon."
)
UNVERIFIED = (
    "Hook CERVEAU (B360) : ta réponse précédente dans cette session s'est terminée sans "
    "vérification de ses chiffres. Dis-le à l'utilisateur et ne t'en sers pas avant de l'avoir "
    "vérifiée."
)
UNVERIFIED_NOTICE = (
    "CERVEAU (B360) : la réponse précédente s'est terminée sans que ses chiffres soient vérifiés."
)


def _cause(exc: BaseException) -> str:
    """What the user is told: a key error's own message (never key material), else its type."""
    keyed = sys.modules.get("core.audit.keyed")
    known = keyed is not None and isinstance(exc, keyed.AuditKeyError)
    return str(exc) if known else type(exc).__name__


def respond(hook_input: Any) -> dict[str, Any]:
    """The hook's JSON answer; empty when the bridge is not declared."""
    try:
        if not b.bridge_declared():
            return {}
    except Exception as exc:
        return {"systemMessage": WARNING.format(cause=f".mcp.json illisible, {type(exc).__name__}")}
    notices: list[str] = []
    context: list[str] = []
    try:
        b.use_core()
        from core.verification import user_said as us

        if not isinstance(hook_input, dict):
            raise ValueError("entrée du hook illisible")
        session = us.session_id_of(hook_input.get("session_id"))
        prompt = hook_input.get("prompt")
        if not isinstance(prompt, str):
            raise ValueError("message absent")
        journal = b.open_journal()
    except Exception as exc:
        return {"systemMessage": WARNING.format(cause=_cause(exc))}
    try:
        us.record_prompt(
            journal, b.load_digester(journal), session, hook_input.get("prompt_id"), prompt
        )
    except Exception as exc:
        notices.append(WARNING.format(cause=_cause(exc)))
    try:
        if us.bridge_used(journal, session):
            context.append(REMINDER)
            last = us.last_answer(journal, session)
            if last is not None and last.get("decision") == "refus":
                context.append(UNVERIFIED)
                notices.append(UNVERIFIED_NOTICE)
    except Exception as exc:
        notices.append(WARNING.format(cause=f"journal illisible, {_cause(exc)}"))
    output: dict[str, Any] = {}
    if notices:
        output["systemMessage"] = " ".join(notices)
    if context:
        output["hookSpecificOutput"] = {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": "\n".join(context),
        }
    return output


def main() -> None:
    c.configure_stdio()
    try:
        hook_input: Any = c.read_hook_input()
    except Exception:
        hook_input = None
    try:
        output = respond(hook_input)
    except Exception as exc:  # fail-open (see the docstring): the prompt goes on, with a warning
        output = {"systemMessage": WARNING.format(cause=type(exc).__name__)}
    b.emit(output)
    sys.exit(0)


if __name__ == "__main__":
    main()

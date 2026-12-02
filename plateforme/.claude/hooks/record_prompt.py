"""UserPromptSubmit hook (B360, ADR-076): the user's figures, proved by their own message.

Registered in the usage folder only (``usage/.claude/settings.json``). Each prompt goes to the audit
journal by its numbers and dates only: keyed ``user-figure`` digests, a nonce each, their signs and
counts, the whole entry sealed (``core.verification.user_said.record_prompt``). Neither the text nor
a number is written or shown. The bridge's ``verifier`` reads these entries for its session; nothing
else proves a figure of the user.

Not a user prompt: an input that carries ``source`` (``poll_event``: the output of Code Mode code
before Claude Code v2.1.328, or anything else) is never recorded as the user's; the journal keeps
its type only (``tour_non_utilisateur``). A prompt without ``prompt_id`` is not recorded either.

Fail-open, by the user's decision of 01/12/2026: whatever goes wrong (no key, journal unwritable,
unreadable input), the prompt still reaches Claude, with a warning to the user (``systemMessage``).
A missing record only makes the bridge refuse the user's figures, never accept another one. The
script therefore exits 0 on its own errors. The settings give it ``onFailure: block`` all the same
(the user's decision C of 02/12/2026): if ``python`` cannot start the script, or it runs past its
30 s timeout, Claude Code blocks the prompt instead of letting it through unrecorded.

Each prompt reminds Claude (``additionalContext``) that the whole text of a turn with figures goes
to ``verifier`` first. It also warns Claude and the user when the previous ``prompt_id`` of the
session (its latest journaled message) has no ``permis`` decision of the Stop hook: that turn
ended unverified at the 8-continuation cap, was interrupted (no Stop hook runs then), or failed on
an API error (``StopFailure``, journaled by ``guard_room``).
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
    "Hook CERVEAU (B360) : avant de finir un tour qui cite un chiffre ou une date, passe à "
    "`verifier` du pont cerveau-plateforme le texte exact de tout le tour (ce que tu as déjà écrit "
    "depuis ce message, suivi de ta réponse finale), puis écris cette réponse telle quelle ; un "
    "hook refuse de finir le tour sinon."
)
UNVERIFIED = (
    "Hook CERVEAU (B360) : ton tour précédent dans cette session s'est terminé sans "
    "vérification acceptée par le hook Stop (chiffres non vérifiés, interruption ou erreur "
    "d'API). S'il citait des chiffres, dis-le à l'utilisateur et ne t'en sers pas avant de les "
    "avoir vérifiés."
)
UNVERIFIED_NOTICE = (
    "CERVEAU (B360) : la réponse précédente s'est terminée sans que ses chiffres soient vérifiés "
    "(ou a été interrompue)."
)


def _cause(exc: BaseException) -> str:
    """What the user is told: a key error's own message (never key material), else its type."""
    keyed = sys.modules.get("core.audit.keyed")
    known = keyed is not None and isinstance(exc, keyed.AuditKeyError)
    return str(exc) if known else type(exc).__name__


def respond(hook_input: Any) -> dict[str, Any]:
    """The hook's JSON answer."""
    notices: list[str] = []
    context = [REMINDER]
    try:
        b.use_core()
        from core.verification import user_said as us

        if not isinstance(hook_input, dict):
            raise ValueError("entrée du hook illisible")
        session = us.session_id_of(hook_input.get("session_id"))
        journal = b.open_journal()
    except Exception as exc:
        return {"systemMessage": WARNING.format(cause=_cause(exc))}
    try:
        previous = us.unanswered(journal, session)  # before this message is journaled
    except Exception as exc:
        previous = False
        notices.append(WARNING.format(cause=f"journal illisible, {_cause(exc)}"))
    origin = hook_input.get("source")
    try:
        if origin is not None:  # not a user prompt: never the user's figures
            us.record_skipped(journal, session, origin)
            return {}
        prompt = hook_input.get("prompt")
        if not isinstance(prompt, str):
            raise ValueError("message absent")
        digester = b.load_digester(journal)
        us.record_prompt(journal, digester, session, hook_input.get("prompt_id"), prompt)
    except Exception as exc:
        notices.append(WARNING.format(cause=_cause(exc)))
    if previous:
        context.append(UNVERIFIED)
        notices.append(UNVERIFIED_NOTICE)
    output: dict[str, Any] = {
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": "\n".join(context),
        }
    }
    if notices:
        output["systemMessage"] = " ".join(notices)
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

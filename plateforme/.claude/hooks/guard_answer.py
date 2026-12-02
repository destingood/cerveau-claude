"""Stop hook (B360, ADR-076, G-9): no unverified figure ends a turn in the usage folder.

Registered in the usage folder only (``usage/.claude/settings.json``), where every turn is checked.
The text of the turn is every text block Claude wrote since the user's last prompt, read from the
transcript (``core.verification.turn_text``), not only ``last_assistant_message``. When that text
shows a figure (any character with a numeric value, a currency or percent sign, a number word), it
needs a sealed verification by the bridge of the same session and the same prompt, ``ok``, whose
draft is that text exactly after normalisation (NFC, white space collapsed, stripped).

Otherwise the turn goes on (``decision: block``) with the reason in French, the user is warned
(``systemMessage``) and the refusal is journaled (POLICY) with the text's keyed digest only, never
the text. Each block is journaled: when Claude Code ends the turn anyway after 8 continuations in a
row, the trace is there, and ``record_prompt`` says so at the next prompt. Also blocked, whatever
the text: a missing ``prompt_id``, background tasks or session crons still pending
(``background_tasks``, ``session_crons``), a transcript that cannot be read, is not understood or
lags behind ``last_assistant_message``, an unreadable journal, a missing key.

What it cannot do: the text has already been shown while it streamed. "Mandatory" means the turn
cannot end on unverified figures without a visible correction and an audit entry, not that the user
never sees them. It does not run on an interrupt (Claude Code skips Stop hooks then).

``onFailure`` has no effect on a Stop hook (Claude Code's documentation). A crash is a block too,
printed as JSON with exit 0 (``run``): Claude Code takes an exit 2 whose stdout is blank and whose
stderr says « No such file » for a missing script, a non-blocking error (second review,
02/12/2026). The journal's lock is waited for ``LOCK_TIMEOUT`` seconds at most, then the turn is
blocked the same way.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from typing import Any

import _bridge as b
import _common as c

REASON = (
    "Tour non vérifié (B360, R1) : {cause}. Passe à `verifier` du pont cerveau-plateforme le "
    "texte exact de tout ce que tu as écrit depuis le message de l'utilisateur, suivi de ce que tu "
    "vas encore écrire, puis écris exactement cela ; ou corrige et vérifie le tout à nouveau."
)
NOTICE = (
    "CERVEAU (B360) : la réponse ci-dessus cite des chiffres ou des dates que le pont n'a pas "
    "vérifiés ; Claude doit la vérifier ou la corriger. Ne t'y fie pas avant."
)
NOT_VERIFIED = "aucune vérification réussie de ce texte exact pour ce message dans cette session"


def respond(hook_input: dict[str, Any]) -> dict[str, Any]:
    """The hook's JSON answer: empty to let the turn end, a block otherwise."""
    b.use_core()
    from core.verification import turn_text as tt
    from core.verification import user_said as us

    session = us.session_id_of(hook_input.get("session_id"))
    continuing = hook_input.get("stop_hook_active") is True
    journal = b.open_journal()
    try:
        prompt_id = us.prompt_id_of(hook_input.get("prompt_id"))
    except ValueError:
        return _block(hook_input, journal, None, "prompt_id absent (version de Claude Code)")
    if hook_input.get("background_tasks") or hook_input.get("session_crons"):
        cause = "tâches en arrière-plan ou planifiées en cours dans la session"
        return _block(hook_input, journal, None, cause)
    try:
        text = tt.turn_text(
            hook_input.get("transcript_path"), hook_input.get("last_assistant_message")
        )
    except tt.TranscriptError as exc:
        return _block(hook_input, journal, None, f"texte du tour illisible : {exc}")
    if not tt.needs_check(text):
        _record(journal, session, prompt_id, "permis", "sans_chiffre", None, continuing, None)
        return {}
    try:
        digester = b.load_digester(journal)
        rows = us.verifications(journal, session, digester)
    except Exception as exc:
        cause = f"clé d'empreinte ou journal illisible ({type(exc).__name__})"
        return _block(hook_input, journal, None, cause)
    if us.verified(rows, digester, prompt_id, text):
        digest = us.draft_digest(digester, text)
        _record(journal, session, prompt_id, "permis", "verifiee", digest, continuing, digester)
        return {}
    return _block(hook_input, journal, (digester, text), NOT_VERIFIED)


def _record(
    journal: Any,
    session: str,
    prompt_id: object,
    decision: str,
    reason: str,
    digest: str | None,
    continuing: bool,
    digester: Any,
) -> None:
    from core.verification import user_said as us

    us.record_answer(
        journal,
        digester,
        session,
        prompt_id,
        decision=decision,
        reason=reason,
        digest=digest,
        continuing=continuing,
    )


def _block(
    hook_input: dict[str, Any], journal: Any, signed: tuple[Any, str] | None, cause: str
) -> dict[str, Any]:
    """Block the end of the turn; journal it by the text's digest when the key is there."""
    notice = NOTICE
    try:
        from core.verification import user_said as us

        digester, text = signed if signed is not None else (None, "")
        digest = None if digester is None else us.draft_digest(digester, text)
        _record(
            journal,
            str(hook_input.get("session_id")),
            hook_input.get("prompt_id"),
            "refus",
            cause,
            digest,
            hook_input.get("stop_hook_active") is True,
            digester,
        )
    except Exception as exc:
        notice += f" (refus non journalisé : {type(exc).__name__})"
    return {"decision": "block", "reason": REASON.format(cause=cause), "systemMessage": notice}


CRASH = "contrôle impossible ({kind})"


def main() -> None:
    b.emit(respond(c.read_hook_input()))


def run(entry: Callable[[], None] = main) -> None:
    """Run ``entry``; whatever it raises blocks the end of the turn by JSON on stdout, exit 0."""
    c.configure_stdio()
    try:
        entry()
    except Exception as exc:
        cause = CRASH.format(kind=type(exc).__name__)
        b.emit(
            {
                "decision": "block",
                "reason": REASON.format(cause=cause),
                "systemMessage": f"{NOTICE} (refus non journalisé : {type(exc).__name__})",
            }
        )
    sys.exit(0)


if __name__ == "__main__":
    run()

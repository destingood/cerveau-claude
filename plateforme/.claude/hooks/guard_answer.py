"""Stop hook (B360, ADR-076, G-9): no unverified figure ends a turn of a bridge session.

Once ``.mcp.json`` declares the bridge, in a session that has used it (``pont_utilise``,
``guard_bridge``), a final answer that holds a number or a date (``numbers.py``, ``dates.py``)
needs a verification by the bridge of the same session and the same prompt, ``ok``, whose draft is
that answer exactly after normalisation (NFC, white space collapsed, stripped). Otherwise the turn
goes on (``decision: block``) with the reason in French, the user is warned (``systemMessage``) and
the refusal is journaled (POLICY) with the answer's keyed digest only, never its text. Each block is
journaled: when Claude Code ends the turn anyway after 8 continuations in a row, the trace is
there, and ``record_prompt`` says so at the next prompt. An unreadable journal, a missing key or a
missing ``last_assistant_message`` blocks too.

What it cannot do: the answer has already been shown while it streamed. "Mandatory" means the turn
cannot end on unverified figures without a visible correction and an audit entry, not that the
user never sees them. It does not run on an interrupt (Claude Code skips Stop hooks then).

``onFailure`` has no effect on a Stop hook (Claude Code's documentation): a crash exits 2, which
sends Claude back to work, like a block.
"""

from __future__ import annotations

from typing import Any

import _bridge as b
import _common as c

REASON = (
    "Réponse non vérifiée (B360, R1) : {cause}. Passe ta réponse finale exacte à `verifier` du "
    "pont cerveau-plateforme, puis rends-la telle quelle, ou corrige-la et vérifie à nouveau."
)
NOTICE = (
    "CERVEAU (B360) : la réponse ci-dessus cite des chiffres ou des dates que le pont n'a pas "
    "vérifiés ; Claude doit la vérifier ou la corriger. Ne t'y fie pas avant."
)
NOT_VERIFIED = "aucune vérification réussie de ce texte exact pour ce message dans cette session"
NO_MESSAGE = "last_assistant_message absent (version de Claude Code à vérifier)"


def respond(hook_input: dict[str, Any]) -> dict[str, Any]:
    """The hook's JSON answer: empty to let the turn end, a block otherwise."""
    if not b.bridge_declared():
        return {}
    b.use_core()
    from core.verification import user_said as us

    session = us.session_id_of(hook_input.get("session_id"))
    prompt_id = hook_input.get("prompt_id")
    continuing = hook_input.get("stop_hook_active") is True
    journal = b.open_journal()
    try:
        if not us.bridge_used(journal, session):
            return {}
    except Exception as exc:
        return _block(hook_input, None, None, f"journal d'audit illisible ({type(exc).__name__})")
    answer = hook_input.get("last_assistant_message")
    if not isinstance(answer, str):
        return _block(hook_input, journal, None, NO_MESSAGE)
    if not us.has_figures(answer):
        _record(journal, session, prompt_id, "permis", "sans_chiffre", None, continuing)
        return {}
    try:
        digester = b.load_digester(journal)
        entries = us.verifications(journal, session)
    except Exception as exc:
        cause = f"clé d'empreinte ou journal illisible ({type(exc).__name__})"
        return _block(hook_input, journal, None, cause)
    if us.verified(entries, digester, prompt_id, answer):
        digest = us.draft_digest(digester, answer)
        _record(journal, session, prompt_id, "permis", "verifiee", digest, continuing, digester)
        return {}
    return _block(hook_input, journal, (digester, answer), NOT_VERIFIED)


def _record(
    journal: Any,
    session: str,
    prompt_id: object,
    decision: str,
    reason: str,
    digest: str | None,
    continuing: bool,
    digester: Any = None,
) -> None:
    from core.verification import user_said as us

    us.record_answer(
        journal,
        session,
        prompt_id,
        decision=decision,
        reason=reason,
        digest=digest,
        key_id=None if digester is None else digester.key_id,
        continuing=continuing,
    )


def _block(
    hook_input: dict[str, Any], journal: Any, signed: tuple[Any, str] | None, cause: str
) -> dict[str, Any]:
    """Block the end of the turn; journal it by the answer's digest when the key is there."""
    notice = NOTICE
    try:
        from core.verification import user_said as us

        if journal is None:
            raise ValueError("journal d'audit illisible")
        digester, answer = signed if signed is not None else (None, "")
        digest = None if digester is None else us.draft_digest(digester, answer)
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


def main() -> None:
    b.emit(respond(c.read_hook_input()))


if __name__ == "__main__":
    c.run_fail_closed(main)

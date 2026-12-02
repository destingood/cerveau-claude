"""The usage folder's room: compaction, settings changes and API errors (B360, ADR-076).

Registered in the usage folder only (``usage/.claude/settings.json``), after the second independent
review of 02/12/2026. One script for three events, each told by ``hook_event_name``:

- ``PreCompact``: every compaction is refused (exit 2), automatic or ``/compact``. A compaction's
  summary takes the place of what Claude wrote before it; the Stop hook reads the turn in the
  transcript, so the room keeps it whole. Claude Code's documentation: blocking an automatic
  compaction triggered by a context-limit error makes the current request fail, which ends the
  turn by ``StopFailure`` below.
- ``ConfigChange``: a change to the user's, the project's or the local settings is refused (exit
  2) while the session runs: hooks and permissions reload live, and the room must stay as it was
  opened. Managed settings (``policy_settings``) cannot be blocked; skills are left through.
- ``StopFailure``: a turn that ends on an API error runs no Stop hook. The journal keeps a
  refusal of that turn (``reponse_finale``, ``refus``, the error's type only, never its text),
  and ``record_prompt`` warns at the next prompt. Claude Code ignores this hook's output and exit
  code.

Fail-closed like the other guards: an input it cannot read is refused (code 2), and each refusal
is journaled (POLICY) by the event and its source only.
"""

from __future__ import annotations

import re
from typing import Any

import _bridge as b
import _common as c

SETTINGS = frozenset({"user_settings", "project_settings", "local_settings"})
COMPACT_REFUSAL = (
    "dossier d'usage du pont : la compaction est refusée, son résumé cacherait au hook Stop ce "
    "que Claude a écrit avant elle ; ouvrir une nouvelle session (B360, ADR-076)"
)
CONFIG_REFUSAL = (
    "dossier d'usage du pont : réglages modifiés pendant la session, changement refusé ; "
    "redémarrer Claude Code pour le prendre en compte (B360, ADR-076)"
)
API_ERROR = "erreur_api:{kind}"


def _failure(hook_input: dict[str, Any]) -> None:
    """Journal the turn's end on an API error as a refusal, by the error's type only."""
    b.use_core()
    from core.verification import user_said as us

    session = us.session_id_of(hook_input.get("session_id"))
    kind = re.sub(r"[^a-z0-9_]", "_", str(hook_input.get("error", "")).lower())[:40]
    journal = b.open_journal()
    us.record_answer(
        journal,
        None,
        session,
        hook_input.get("prompt_id"),
        decision="refus",
        reason=API_ERROR.format(kind=kind or "inconnue"),
        digest=None,
        continuing=False,
    )


def main() -> None:
    hook_input = c.read_hook_input()
    event = hook_input.get("hook_event_name")
    if event == "PreCompact":
        c.deny(hook_input, f"PreCompact:{hook_input.get('trigger')}", COMPACT_REFUSAL)
    elif event == "ConfigChange":
        source = hook_input.get("source")
        if not isinstance(source, str) or source in SETTINGS:
            c.deny(hook_input, f"ConfigChange:{source}", CONFIG_REFUSAL)
    elif event == "StopFailure":
        _failure(hook_input)
    else:
        raise ValueError(f"événement inattendu : {event!r}")


if __name__ == "__main__":
    c.run_fail_closed(main)

"""The key of the bridge's keyed digests (B362, ADR-077): Claude Code never reads nor writes it.

The key lives outside the repository: a generic credential of the Windows Credential Manager
(``CERVEAU/audit-key``), or ``~/.config/cerveau/audit.key`` elsewhere. ``guard_shell`` refuses:

- inline code that names a Credential Manager reader or writer (``CredRead``, ``CredWrite``,
  ``CredEnumerate``, ``CredDelete``, ``Get-StoredCredential``), ``keyring get|set``, the
  loader ``load_audit_key`` or the target's constant ``AUDIT_KEY_TARGET``: in an interpreter
  (``python -c``, a heredoc, ``node -e``...) and in any PowerShell command but a search;
- ``cmdkey`` with ``/add``, ``/generic`` or ``/delete`` on ``CERVEAU/audit-key`` (or on a target
  it cannot read, a variable);
- a read of ``audit.key`` or of ``.config/cerveau`` (``_common.read_protection_reason`` covers
  the paths, ``protect_paths`` the writes).

Naming them as plain text stays allowed (``git grep -n AUDIT_KEY_TARGET``, ``cmdkey /list``),
and ``cerveau audit enroll`` is already the user's alone (reserved word). Like the rest of the
hooks this is a convenience: a script written to a file and then run is not read (B4). On one OS
account nothing enforced by the OS keeps the key from Claude Code (ADR-077).
"""

from __future__ import annotations

import re

CODE_REFUSAL = (
    "code qui lit ou écrit le Gestionnaire d'identification ou la clé d'empreinte du journal "
    "interdit (R6, ADR-077) : seul l'utilisateur la crée, par cerveau audit enroll"
)
CMDKEY_REFUSAL = (
    "cmdkey sur CERVEAU/audit-key interdit (R6, ADR-077) : la clé d'empreinte n'est créée, "
    "remplacée ou supprimée que par l'utilisateur ; cmdkey /list reste permis"
)
FILE_REFUSAL = (
    "lecture ou écriture de la clé d'empreinte du journal (audit.key, ~/.config/cerveau) "
    "interdite (R6, ADR-077)"
)
TARGET = "cerveau/audit-key"
_KEY_CODE = re.compile(
    r"cred(?:read|write|enumerate|delete)|get-storedcredential|\bkeyring\b[\s\"',.()-]+(?:get|set)"
    r"|\bload_audit_key\b|\bAUDIT_KEY_TARGET\b",
    re.IGNORECASE,
)
_KEY_FILE = re.compile(r"audit\.key|\.config/+cerveau(?![\w-])", re.IGNORECASE)
_CMDKEY_WRITE = re.compile(r"^/(?:add|generic|delete)(?::|$)", re.IGNORECASE)
# Commands that search or print text: naming the readers there reads nothing.
SEARCHES = frozenset(
    {
        "git", "grep", "egrep", "fgrep", "rg", "select-string", "sls", "findstr", "echo",
        "printf", "write-output", "write-host",
    }
)  # fmt: skip


def mentions_key_file(text: str) -> bool:
    return bool(_KEY_FILE.search(text.replace("\\", "/")))


def check_segment(
    raw: str,
    heredoc: str,
    tokens: list[str],
    cmd_index: int | None,
    cmd: str,
    interpreter: bool,
    powershell: bool,
) -> str | None:
    """Reasons found in one simple command (``cmd`` is its lower-case command word)."""
    args = tokens[cmd_index + 1 :] if cmd_index is not None else []
    if cmd == "cmdkey":
        targets = [a for a in args if _CMDKEY_WRITE.match(a)]
        named = " ".join(targets).lower().replace("\\", "/")
        dynamic = any(mark in named for mark in ("$", "%", "*", "`", "…"))
        if targets and (TARGET in named or dynamic):
            return CMDKEY_REFUSAL
        return None
    if cmd == "keyring" and any(a.lower() in ("get", "set") for a in args):
        return CODE_REFUSAL
    code = raw + "\n" + heredoc
    runs_code = interpreter or (powershell and cmd not in SEARCHES)
    if runs_code and _KEY_CODE.search(code):
        return CODE_REFUSAL
    return None

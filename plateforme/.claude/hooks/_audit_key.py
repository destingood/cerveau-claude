"""The key of the bridge's keyed digests (B362, ADR-077): Claude Code never reads nor writes it.

The key lives outside the repository: a generic credential of the Windows Credential Manager
(``CERVEAU/audit-key``), or ``~/.config/cerveau/audit.key`` elsewhere. ``guard_shell`` refuses:

- inline code that names a Credential Manager reader or writer (``CredRead``, ``CredWrite``,
  ``CredEnumerate``, ``CredDelete``, ``Get-StoredCredential``), ``keyring get|set``, or the code
  that loads, stores, enrols or uses the key (``core.audit.keyed``, ``core.keystore``, its
  ``posixfile`` backend however it is reached, ``load_audit_key``, ``AuditKey``,
  ``default_store``, ``record_enrolment``, ``.raw(``...), or
  that runs the command line from Python: in an interpreter (``python -c``, ``-m``, a heredoc,
  ``node -e``...) and in any PowerShell command but a search;
- ``cmdkey`` anywhere in a command, and the target ``CERVEAU/audit-key`` written anywhere, except
  a plain ``cmdkey /list`` (with or without ``:target``);
- a read or a write of ``audit.key`` or of ``.config/cerveau``, globs included, and a copy,
  archive or sync of a folder that holds them (``tar``, ``cp``, ``rsync``, ``zip``,
  ``Copy-Item``, ``python -m zipfile``...);
- ``cerveau`` launched with an expansion, a backtick or through ``xargs``, ``script``,
  ``unbuffer``, ``expect``, ``socat`` or ``winpty``, and any ``cerveau audit`` subcommand but
  ``verify``, ``head`` and ``tail`` (``enroll`` is the user's alone).

Naming them as plain text stays allowed (``git grep -n AUDIT_KEY_TARGET``, ``cmdkey /list``).
These rules stop the plain forms only: a name split in pieces (``'Cred'+'ReadW'``), ``getattr``
or a script written to a file then run (B4) gets through. On one OS account, any code the session
runs can read or replace the key (ADR-077).
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Callable

CODE_REFUSAL = (
    "code qui lit ou écrit le Gestionnaire d'identification ou la clé d'empreinte du journal "
    "interdit (R6, ADR-077) : seul l'utilisateur la crée, par cerveau audit enroll"
)
CMDKEY_REFUSAL = (
    "cmdkey ou la cible CERVEAU/audit-key interdits (R6, ADR-077) : la clé d'empreinte n'est "
    "créée, remplacée ou supprimée que par l'utilisateur ; seul cmdkey /list reste permis"
)
FILE_REFUSAL = (
    "lecture ou écriture de la clé d'empreinte du journal (audit.key, ~/.config/cerveau) "
    "interdite (R6, ADR-077)"
)
COPY_REFUSAL = (
    "copie ou archive d'un dossier qui contient la clé d'empreinte du journal "
    "(~/.config/cerveau) interdite (R6, ADR-077)"
)
LAUNCH_REFUSAL = (
    "cerveau lancé par une expansion, un backtick, xargs, script, unbuffer, expect, socat ou "
    "winpty, ou cerveau audit autre que verify, head et tail : refusé (ADR-077 ; l'enrôlement "
    "de la clé d'empreinte est réservé à l'utilisateur)"
)
TARGET = "cerveau/audit-key"
_KEY_CODE = re.compile(
    r"cred(?:read|write|enumerate|delete)|get-storedcredential|\bkeyring\b[\s\"',.()-]+(?:get|set)"
    r"|\bload_audit_key\b|\bAUDIT_KEY_TARGET\b"
    # the code that loads, stores, enrols or uses the key, and the command line run from Python
    r"|core\.audit\.keyed|core\.keystore|\bposixfile\b"
    r"|from\s+core\.audit\s+import[^\n;]*\bkeyed\b"
    r"|\brecord_enrolment\b|\bAuditKey\b|\bDigester\b|\bdefault_store\b|\bFileKeyStore\b"
    r"|\bCredentialStore\b|\bread_generic\b|\bwrite_generic\b|\bbridge_digester\b"
    r"|\.raw\(|\.mac\(|\.to_text\(|\.matches\(|\.keyed\b|interfaces\.cli\.(?:main|audit_key)"
    r"|\benroll_command\b",
    re.IGNORECASE,
)
_KEY_FILE = re.compile(r"audit\.key(?![\w])|\.config/+cerveau(?![\w-])", re.IGNORECASE)
_CMDKEY_WRITE = re.compile(r"^/(?:add|generic|delete)(?::|$)", re.IGNORECASE)
_CMDKEY = re.compile(r"(?<![\w-])cmdkey(?![\w-])", re.IGNORECASE)
_CMDKEY_LIST = re.compile(r"\s*(?:&\s*)?['\"]?cmdkey(?:\.exe)?['\"]?\s+/list(?::\S+)?\s*", re.I)
_TARGET_TEXT = re.compile(r"cerveau[/\\]+audit-key", re.IGNORECASE)
# `cerveau` as a command word, not inside a path (`~/.config/cerveau/`) or a name (`cerveau-x`).
_CERVEAU = re.compile(r"(?<![\w.\\-])cerveau(?:\.exe)?(?![\w./\\-])|interfaces\.cli\b", re.I)
_LAUNCH_TRICKS = re.compile(
    r"[$`]|(?<![\w-])(?:xargs|script|unbuffer|expect|socat|winpty)(?![\w-])", re.IGNORECASE
)
READ_ONLY_AUDIT = frozenset({"verify", "head", "tail", "--help", "-h"})
# Commands that search or print text: naming the readers there reads nothing.
SEARCHES = frozenset(
    {
        "git", "grep", "egrep", "fgrep", "rg", "select-string", "sls", "findstr", "echo",
        "printf", "write-output", "write-host",
    }
)  # fmt: skip
# Copy, archive and sync tools: given a folder that holds the key, they take it out.
COPIERS = frozenset(
    {
        "tar", "bsdtar", "gtar", "cp", "rsync", "zip", "7z", "7za", "7zz", "cpio", "pax",
        "ditto", "scp", "rclone", "compress-archive", "copy-item", "cpi", "copy", "robocopy",
        "xcopy",
    }
)  # fmt: skip
ARCHIVE_MODULES = frozenset({"zipfile", "tarfile", "shutil"})


def mentions_key_file(text: str) -> bool:
    return bool(_KEY_FILE.search(text.replace("\\", "/")))


def check_text(command: str) -> str | None:
    """``cmdkey`` or the key's target anywhere in a command: refused, but for a plain listing."""
    if _CMDKEY_LIST.fullmatch(command):
        return None
    if _CMDKEY.search(command) or _TARGET_TEXT.search(command):
        return CMDKEY_REFUSAL
    return None


def copies_key(
    cmd: str, args: list[str], interpreter: bool, holds: Callable[[str], bool]
) -> str | None:
    """A copy, archive or sync of a folder that holds the key (``holds`` resolves a word)."""
    archive = interpreter and any(
        a == "-m" and b.lower() in ARCHIVE_MODULES for a, b in itertools.pairwise(args)
    )
    if (archive or cmd in COPIERS) and any(holds(arg) for arg in args):
        return COPY_REFUSAL
    return None


def _cerveau_subcommand(tokens: list[str], cmd: str) -> list[str] | None:
    """The words after ``cerveau`` run as the command (or after the command-line module),
    ``None`` when it is not run."""
    for index, token in enumerate(tokens):
        name = re.split(r"[\\/]", token.strip("'\""))[-1].lower().removesuffix(".exe")
        if (cmd == "cerveau" and name == "cerveau") or "interfaces.cli" in token:
            return [t.lower() for t in tokens[index + 1 :] if not t.startswith("-")]
    return None


def check_launch(raw: str, heredoc: str, tokens: list[str], cmd: str) -> str | None:
    """``cerveau`` hidden behind an expansion or a terminal wrapper, or ``cerveau audit``
    writing: the reserved-word check cannot see through those (B362 relies on it)."""
    if cmd in SEARCHES:
        return None
    text = raw + "\n" + heredoc
    words = _cerveau_subcommand(tokens, cmd)
    shown = " ".join(tokens) if words is not None else ""
    if (_CERVEAU.search(text) and _LAUNCH_TRICKS.search(text)) or _LAUNCH_TRICKS.search(shown):
        return LAUNCH_REFUSAL
    if words and words[0] == "audit" and (len(words) < 2 or words[1] not in READ_ONLY_AUDIT):
        return LAUNCH_REFUSAL
    return None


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
    return check_launch(raw, heredoc, tokens, cmd)

"""`cerveau audit enroll [--rotate]`: create the key of the bridge's keyed digests (B362, ADR-077).

The user runs it at an interactive terminal of the Windows account where Claude Code runs (the
bridge runs there too). The key goes to the Credential Manager on Windows, to
``~/.config/cerveau/audit.key`` (0600, folder 0700) elsewhere; it is never shown, logged nor
journaled (D4): only its key ID is printed and journaled (``CONFIG_CHANGE``, D5), and the bridge
refuses a key whose ID is not the latest enrolled. ``--rotate`` replaces the key, which is gone:
no archive (D3). Claude Code's hooks refuse the command.
"""

from __future__ import annotations

from typing import Annotated

import typer

from core.audit import AuditError, AuditJournal, default_journal_path, keyed
from core.execution.reconcile import interactive_terminal
from interfaces.cli.common import EXIT_BLOCKED, EXIT_ERROR, fail, project_root


def enroll_command(
    rotate: Annotated[
        bool,
        typer.Option(
            "--rotate", help="Remplacer la clé existante ; l'ancienne est détruite, sans archive."
        ),
    ] = False,
) -> None:
    """Crée la clé d'empreinte du pont MCP ; seul son identifiant est affiché et journalisé."""
    if not interactive_terminal():
        fail(
            "Enrôlement refusé : il se fait par l'utilisateur, dans un terminal interactif "
            "(ADR-077).",
            EXIT_BLOCKED,
        )
    try:
        store = keyed.default_store()
        existing = store.exists()
        if existing and not rotate:
            fail(
                "Une clé d'empreinte existe déjà : `cerveau audit enroll --rotate` la remplace "
                "(l'ancienne est détruite ; les empreintes passées ne se recalculent plus).",
                EXIT_ERROR,
            )
        key = keyed.AuditKey.generate()
        store.save(key)
    except keyed.AuditKeyError as exc:
        fail(f"Enrôlement impossible : {exc}.", EXIT_ERROR)
    try:
        journal = AuditJournal(default_journal_path(project_root()))
        keyed.record_enrolment(journal, key, rotated=existing)
    except (AuditError, OSError) as exc:
        fail(
            f"Clé {key.key_id} enregistrée, mais l'enrôlement n'a pas pu être journalisé "
            f"({type(exc).__name__}) : le pont la refusera. Relancez avec --rotate.",
            EXIT_ERROR,
        )
    verb = "remplacée" if existing else "créée"
    typer.echo(f"Clé d'empreinte {verb} : identifiant {key.key_id} (la clé n'est jamais affichée).")
    typer.echo(
        "Le pont MCP refuse de démarrer sans elle. Vérification sous Windows : "
        "cmdkey /list:CERVEAU/audit-key."
    )

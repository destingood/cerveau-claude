"""`cerveau emploi profil`: the user's job profile, created, imported and checked (ADR-078);
`cerveau emploi effacer --confirmer`: the offers, applications and e-mails erased (ADR-081).

The user runs these commands in their own terminal; no tool writes the profile. ``init`` copies
the template, ``importer`` converts the ``cv.json`` of the ``carriere-commerciale`` skill, and
neither overwrites an existing profile. ``check`` says what the profile holds by count, and every
problem by its path: nothing printed quotes a value of the profile. ``effacer`` deletes nothing
without ``--confirmer``, never touches the profile, and journals counts only.
"""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Annotated

import typer

from core.audit.chain import AuditJournal, default_journal_path
from core.emploi.importer import CvImportError, from_cv_json, to_yaml
from core.emploi.profile import ProfileError, load_profile, profile_location
from core.orchestrator.packs import PACKS_DIR
from interfaces.cli.common import EXIT_ERROR, fail, project_root
from plugins.emploi.retention import IncompleteErase, erase
from plugins.emploi.storage import StorageError

TEMPLATE = PACKS_DIR / "emploi" / "exemples" / "profil.modele.yaml"
PRIVATE_DIR, PRIVATE_FILE = 0o700, 0o600

emploi_app = typer.Typer(help="Emploi & CV : ton profil, tes CV (ADR-078).", no_args_is_help=True)
profile_app = typer.Typer(
    help="Profil d'emploi : var/emploi/profil.yaml, hors du dépôt.", no_args_is_help=True
)
emploi_app.add_typer(profile_app, name="profil")


def _target() -> Path:
    return profile_location(project_root())


def _write_new(path: Path, text: str) -> None:
    """Write a profile that does not exist yet, readable by the user alone where it can be."""
    if path.exists() or path.is_symlink():
        fail(f"Profil déjà présent : {path} (rien n'est écrasé).", EXIT_ERROR)
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, PRIVATE_DIR)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, PRIVATE_FILE)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        file.write(text)


def _summary(path: Path) -> None:
    try:
        profil = load_profile(path)
    except ProfileError as exc:
        typer.echo(f"Profil à corriger ({path}) :", err=True)
        for problem in exc.problems:
            typer.echo(f"- {problem}", err=True)
        raise typer.Exit(EXIT_ERROR) from None
    results = sum(len(experience.resultats) for experience in profil.experiences)
    typer.echo(
        f"Profil valide ({path}) : {len(profil.experiences)} expérience(s), {results} "
        f"résultat(s), {len(profil.formations)} formation(s), {len(profil.competences)} "
        f"compétence(s), {len(profil.langues)} langue(s)."
    )


@profile_app.command("init")
def init() -> None:
    """Crée var/emploi/profil.yaml depuis le modèle, à remplir (jamais d'écrasement)."""
    path = _target()
    _write_new(path, TEMPLATE.read_text(encoding="utf-8"))
    typer.echo(
        f"Profil créé : {path}. Remplace chaque A_DEFINIR, puis `cerveau emploi profil check`."
    )


@profile_app.command("check")
def check() -> None:
    """Vérifie le profil : comptes, ou chaque problème par son chemin (jamais une valeur)."""
    _summary(_target())


@profile_app.command("importer")
def import_cv(
    source: Annotated[Path, typer.Argument(help="Le cv.json de la skill carriere-commerciale.")],
) -> None:
    """Crée var/emploi/profil.yaml depuis un cv.json (jamais d'écrasement), puis le vérifie."""
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
        profile = from_cv_json(data)
    except (OSError, UnicodeDecodeError) as exc:
        fail(f"cv.json illisible ({type(exc).__name__}).", EXIT_ERROR)
    except json.JSONDecodeError as exc:
        fail(f"cv.json : JSON invalide (ligne {exc.lineno}).", EXIT_ERROR)
    except CvImportError as exc:
        fail(str(exc), EXIT_ERROR)
    path = _target()
    _write_new(path, to_yaml(profile))
    typer.echo(f"Profil importé : {path}.")
    _summary(path)


def _journal_erase(root: Path, counts: dict[str, object]) -> None:
    AuditJournal(default_journal_path(root)).append(
        actor="owner",
        event="DECISION",
        request_id=f"emploi-effacer-{uuid.uuid4().hex[:12]}",
        payload={"effacement": "emploi", **counts},  # counts only (R6)
    )


@emploi_app.command("effacer")
def erase_all(
    confirmer: Annotated[
        bool, typer.Option("--confirmer", help="Efface vraiment : sans lui, rien n'est effacé.")
    ] = False,
) -> None:
    """Efface offres, candidatures et courriels .eml (ADR-081) ; garde le profil et les PDF."""
    if not confirmer:
        fail(
            "Rien n'est effacé : relance avec --confirmer pour effacer les offres, les "
            "candidatures et leurs courriels .eml (le profil et les PDF de sorties/ restent).",
            EXIT_ERROR,
        )
    root = project_root()
    try:
        done = erase(root)
    except StorageError as exc:
        fail(str(exc), EXIT_ERROR)
    except IncompleteErase as stopped:  # something went: the journal says so (R11)
        _journal_erase(
            root,
            {
                "incomplet": True,
                "erreur": stopped.error,
                "chemins_effaces": stopped.removed,
                **stopped.planned.model_dump(),
            },
        )
        fail(f"Effacement incomplet ({stopped.error}) : relance la commande.", EXIT_ERROR)
    except OSError as exc:
        fail(f"Effacement incomplet ({type(exc).__name__}) : relance la commande.", EXIT_ERROR)
    _journal_erase(root, done.model_dump())
    typer.echo(
        f"Effacé : {done.offres} offre(s), {done.candidatures} candidature(s), "
        f"{done.courriels} courriel(s) .eml. Le profil et les PDF de sorties/ restent."
    )


__all__ = ["emploi_app"]

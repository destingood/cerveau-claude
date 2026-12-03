"""How long the emploi plugin keeps offers and applications (ADR-081, « 12 mois »).

- **Purge**, at the start of every call of an emploi tool, once the policy let the call run:
  an application whose last event came before the day ``conservation.mois`` months back is
  deleted with its ``.eml`` files; then every offer whose last event (first read, given again)
  came before that day and that no kept application answers. Nothing is created: a database not
  there yet stays absent.
- **Erase**, by hand (``cerveau emploi effacer --confirmer``): both databases, their SQLite side
  files and the applications' e-mails. Never the profile, the local key or the PDFs under
  ``sorties/`` (B375).

The audit journal keeps counts only (R6, R11): how many offers, applications and e-mails went,
never an identifier, a title or a company.

A purge the system stops (an ``.eml`` made read-only or held open on Windows, a spoiled database)
fails closed with a refusal that names no path and says how to get out of it (review of PR3): the
retention is never skipped. An erase stopped once something went raises ``IncompleteErase``, which
the command journals (R11).
"""

from __future__ import annotations

import shutil
from collections.abc import Callable
from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from core.audit.chain import AuditJournal, default_journal_path
from core.emploi.applications import months_before
from plugins.emploi import applications as application_files
from plugins.emploi import offers as offer_files
from plugins.emploi.applications import APPLICATIONS_DIR, ApplicationStore
from plugins.emploi.offers import OfferStore
from plugins.emploi.storage import StorageError, is_link, refuse_links

SIDE_FILES = ("-journal", "-wal", "-shm")
# None names a path (the adapter journals error texts).
REMEDY = "pour repartir de zéro, lance toi-même : cerveau emploi effacer --confirmer"
PURGE_STOPPED = (
    "conservation impossible : le système a refusé de supprimer un courriel .eml périmé ({}) "
    "(lecture seule, ou ouvert dans un autre programme ?) ; rien n'est lu ni écrit. Retire sa "
    "protection ou ferme-le, ou " + REMEDY
)
# The refusals of a database the erase deletes all the same: they point to it.
_ERASABLE = frozenset(
    {
        application_files.UNREADABLE,
        application_files.UNUSABLE,
        offer_files.UNREADABLE,
        offer_files.UNUSABLE,
    }
)


def purge_refusal(error: Exception) -> str:
    """What the user reads when the purge could not run: the refusal, with the way out."""
    if isinstance(error, StorageError):
        text = str(error)
        return f"{text} ; {REMEDY}" if text in _ERASABLE else text
    return PURGE_STOPPED.format(type(error).__name__)


class IncompleteErase(Exception):
    """An erase the system stopped once something already went: what was to go, how many paths
    went, and the kind of error (never a path)."""

    def __init__(self, planned: Purged, removed: int, error: str) -> None:
        super().__init__(error)
        self.planned = planned
        self.removed = removed
        self.error = error


class Purged(BaseModel):
    """What a purge or an erase deleted, by count."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    offres: int
    candidatures: int
    courriels: int

    def any(self) -> bool:
        return bool(self.offres or self.candidatures or self.courriels)


def _emails(folder: Path) -> int:
    return sum(1 for path in folder.glob("*.eml"))


def _drop_folder(home: Path, folder: Path) -> int:
    """The application's folder and its e-mails, without following a link; their count."""
    refuse_links(home, folder)
    if not folder.is_dir():
        return 0
    found = _emails(folder)
    shutil.rmtree(folder)  # an OSError here stops the purge: the call is refused (purge_refusal)
    return found


def purge(home: Path, months: int, today: date) -> Purged:
    """Delete what the retention no longer keeps; journal the counts when anything went."""
    cutoff = months_before(today, months).isoformat()
    applications = ApplicationStore(home)
    every = applications.every()
    gone = [found for found in every if found.dernier_evenement < cutoff]
    emails = sum(_drop_folder(home, home / APPLICATIONS_DIR / found.id) for found in gone)
    if gone:
        applications.delete([found.id for found in gone])
    kept = frozenset(found.offre_id for found in every if found not in gone)
    offers = OfferStore(home)
    expired = offers.expired(cutoff, kept)
    if expired:
        offers.delete(expired)
    done = Purged(offres=len(expired), candidatures=len(gone), courriels=emails)
    if done.any():
        AuditJournal(default_journal_path(home)).append(
            actor="policy",
            event="POLICY",
            request_id=f"emploi-conservation-{today.isoformat()}",
            payload={"conservation": "emploi", "mois": months, **done.model_dump()},
        )
    return done


def _count(read: Callable[[], int]) -> int:
    try:
        return read()
    except StorageError:
        return 0  # an unreadable database is still deleted, its rows uncounted


def _remove(path: Path) -> int:
    """``path`` itself: a link or a junction is removed, never followed; 1 when something went."""
    if is_link(path) or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)
    else:
        return 0
    return 1


def erase(home: Path) -> Purged:
    """Every offer, application and e-mail of ``home``; the profile and the PDFs stay. Stopped
    by the system once something went: ``IncompleteErase``."""
    offers = OfferStore(home)
    applications = ApplicationStore(home)
    refuse_links(home, offers.path.parent)  # var/ and var/emploi/ themselves: never followed
    folder = home / APPLICATIONS_DIR
    emails = 0 if is_link(folder) or not folder.is_dir() else _emails_below(folder)
    done = Purged(
        offres=_count(lambda: offers.recent()[1]),
        candidatures=_count(lambda: len(applications.every())),
        courriels=emails,
    )
    targets = [
        path
        for database in (offers.path, applications.path)
        for path in (database, *(database.with_name(database.name + s) for s in SIDE_FILES))
    ]
    removed = 0
    try:
        for path in (*targets, folder):
            removed += _remove(path)
    except OSError as exc:
        if not removed:
            raise  # nothing went: nothing to journal
        raise IncompleteErase(done, removed, type(exc).__name__) from None
    return done


def _emails_below(folder: Path) -> int:
    return sum(
        _emails(inner) for inner in folder.iterdir() if inner.is_dir() and not is_link(inner)
    )


__all__ = [
    "PURGE_STOPPED",
    "REMEDY",
    "IncompleteErase",
    "Purged",
    "erase",
    "purge",
    "purge_refusal",
]

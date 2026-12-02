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
"""

from __future__ import annotations

import shutil
from collections.abc import Callable
from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from core.audit.chain import AuditJournal, default_journal_path
from core.emploi.applications import months_before
from plugins.emploi.applications import APPLICATIONS_DIR, ApplicationStore
from plugins.emploi.offers import OfferStore
from plugins.emploi.storage import StorageError, refuse_links

SIDE_FILES = ("-journal", "-wal", "-shm")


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
    shutil.rmtree(folder)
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


def _remove(path: Path) -> None:
    """``path`` itself: a link is removed, never followed."""
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def erase(home: Path) -> Purged:
    """Every offer, application and e-mail of ``home``; the profile and the PDFs stay."""
    offers = OfferStore(home)
    applications = ApplicationStore(home)
    refuse_links(home, offers.path.parent)  # var/ and var/emploi/ themselves: never followed
    folder = home / APPLICATIONS_DIR
    emails = 0 if folder.is_symlink() or not folder.is_dir() else _emails_below(folder)
    done = Purged(
        offres=_count(lambda: offers.recent()[1]),
        candidatures=_count(lambda: len(applications.every())),
        courriels=emails,
    )
    for database in (offers.path, applications.path):
        for path in (database, *(database.with_name(database.name + s) for s in SIDE_FILES)):
            _remove(path)
    _remove(folder)
    return done


def _emails_below(folder: Path) -> int:
    return sum(
        _emails(inner) for inner in folder.iterdir() if inner.is_dir() and not inner.is_symlink()
    )


__all__ = ["Purged", "erase", "purge"]

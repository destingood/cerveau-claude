"""Where the ``candidatures`` tool keeps the user's applications: ``var/emploi/candidatures.db``
(ADR-081), opened as the offers' database (``PrivateDatabase``: 0600, no link followed, the same
regular file when SQLite opens it, a clean refusal that names no path).

One application per offer kept by ``offres``. Each row holds its status, the day it was created,
the days the user gave (sent, last status), and its last event: the day of the last call that
changed it, from which the retention counts (``plugins/emploi/retention.py``). Its ``.eml`` files
live under ``var/emploi/candidatures/<id>/`` and go with it.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict

from core.emploi.applications import Status, application_id
from core.emploi.profile import OUTPUT_DIR
from plugins.emploi.offers import PrivateDatabase

APPLICATIONS_FILE = OUTPUT_DIR.parent / "candidatures.db"
APPLICATIONS_DIR = OUTPUT_DIR.parent / "candidatures"
MAX_LISTED = 50
# Neither names a path (the adapter journals error texts).
UNREADABLE = (
    "base des candidatures illisible (abîmée, ou pas une base SQLite) : rien n'est lu ni écrit"
)
UNUSABLE = (
    "fichier des candidatures inutilisable (lien, dossier, droits ou fichier remplacé) : rien "
    "n'est lu ni écrit"
)
_COLUMNS = "id, offre_id, statut, cree_le, envoyee_le, statut_le, dernier_evenement"
_SELECT = (
    "SELECT id, offre_id, statut, cree_le, envoyee_le, statut_le, dernier_evenement "
    "FROM candidatures"
)
_SCHEMA = (
    """
CREATE TABLE IF NOT EXISTS candidatures (
    id TEXT PRIMARY KEY,
    offre_id TEXT NOT NULL UNIQUE,
    statut TEXT NOT NULL,
    cree_le TEXT NOT NULL,
    envoyee_le TEXT,
    statut_le TEXT,
    dernier_evenement TEXT NOT NULL
)
""",
)


class StoredApplication(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    offre_id: str
    statut: Status
    cree_le: str  # AAAA-MM-JJ: the day of the call that created it
    envoyee_le: str | None  # the day the user gave
    statut_le: str | None  # the day the user gave for the last status
    dernier_evenement: str  # the day of the last call that changed it


class ApplicationStore(PrivateDatabase):
    """The applications of ``home``."""

    def __init__(self, home: Path) -> None:
        super().__init__(home, APPLICATIONS_FILE, _SCHEMA, UNREADABLE, UNUSABLE)

    def create(self, offre_id: str, today: str) -> StoredApplication:
        """The application of ``offre_id``: created as a draft if new, as it is otherwise."""
        key = application_id(offre_id)
        with self._connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO candidatures VALUES (?, ?, 'brouillon', ?, NULL, NULL, ?)",
                (key, offre_id, today, today),
            )
            row = db.execute(_SELECT + " WHERE id = ?", (key,)).fetchone()
        return _application(row)

    def get(self, key: str) -> StoredApplication | None:
        if self._absent():
            return None
        with self._connect() as db:
            row = db.execute(_SELECT + " WHERE id = ?", (key,)).fetchone()
        return None if row is None else _application(row)

    def change(
        self, key: str, status: Status, day: str, today: str, *, sent: bool = False
    ) -> StoredApplication:
        """``status`` from the user's ``day``; ``sent``: ``day`` is also the sending day."""
        with self._connect() as db:
            db.execute(
                "UPDATE candidatures SET statut = ?, statut_le = ?, dernier_evenement = ?, "
                "envoyee_le = CASE WHEN ? THEN ? ELSE envoyee_le END WHERE id = ?",
                (status, day, today, sent, day, key),
            )
            row = db.execute(_SELECT + " WHERE id = ?", (key,)).fetchone()
        return _application(row)

    def touch(self, key: str, today: str) -> None:
        """An e-mail written for it is an event of the application."""
        with self._connect() as db:
            db.execute("UPDATE candidatures SET dernier_evenement = ? WHERE id = ?", (today, key))

    def every(self) -> list[StoredApplication]:
        """Every application, the latest event first."""
        if self._absent():
            return []
        with self._connect() as db:
            rows = db.execute(_SELECT + " ORDER BY dernier_evenement DESC, id").fetchall()
        return [_application(row) for row in rows]

    def delete(self, keys: list[str]) -> None:
        with self._connect() as db:
            for key in keys:
                db.execute("DELETE FROM candidatures WHERE id = ?", (key,))


def _application(row: tuple[str, ...]) -> StoredApplication:
    return StoredApplication.model_validate(dict(zip(_COLUMNS.split(", "), row, strict=True)))


__all__ = [
    "APPLICATIONS_DIR",
    "APPLICATIONS_FILE",
    "MAX_LISTED",
    "ApplicationStore",
    "StoredApplication",
]

"""Where the ``offres`` tool keeps the offers the user gave: ``var/emploi/offres.db`` (ADR-080).

SQLite, under the rules of the plugin's other files (``plugins/emploi/storage.py``): the folders
are the user's alone (0700), the database file is created 0600 before SQLite opens it (SQLite
gives its journal the database's mode), and no component from ``var/`` to the file may be a
link: the file is opened without following one (``O_NOFOLLOW``), set to 0600 through that
descriptor, and must still be the same regular file (device and inode) when SQLite opens it. A
SQLite error (a corrupt file, or not a database) is a ``StorageError`` that names no path.
``PrivateDatabase`` holds these rules for every database of the plugin: the applications'
(``candidatures.db``, ADR-081) opens the same way.

Each offer is kept with its text, its source (``coller`` or ``lien``), the address the
user gave, the day it was read (``lu_le``) and the SHA-256 of its lines; the same offer given
twice is one row, kept as first read. The rules read it again at each call
(``core/emploi/offer.py``), so nothing derived from it can drift from its text.

An offer is kept ``conservation.mois`` months (``config/emploi.yaml``, « 12 mois », ADR-081)
after its last event: the day it was first read, the last day it was given again
(``offres_evenements``), or an event of its application (``plugins/emploi/retention.py``).
"""

from __future__ import annotations

import contextlib
import os
import sqlite3
import stat
from collections.abc import Iterator
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from core.emploi.offer import content_digest, offer_id
from core.emploi.profile import OUTPUT_DIR
from plugins.emploi.storage import (
    FILE_MODE,
    NO_FOLLOW,
    StorageError,
    create_new,
    private_folder,
    refuse_links,
)

OFFERS_FILE = OUTPUT_DIR.parent / "offres.db"
MAX_LISTED = 50
# Neither names a path (the adapter journals error texts).
UNREADABLE = "base des offres illisible (abîmée, ou pas une base SQLite) : rien n'est lu ni écrit"
UNUSABLE = (
    "fichier des offres inutilisable (lien, dossier, droits ou fichier remplacé) : rien n'est lu "
    "ni écrit"
)
Source = Literal["coller", "lien"]
_SELECT = "SELECT id, source, url, lu_le, sha256, texte FROM offres"
_SCHEMA = (
    """
CREATE TABLE IF NOT EXISTS offres (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    url TEXT,
    lu_le TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    texte TEXT NOT NULL
)
""",
    # ADR-081: the last day an offer was given again; its first reading stays in lu_le.
    """
CREATE TABLE IF NOT EXISTS offres_evenements (
    id TEXT PRIMARY KEY,
    le TEXT NOT NULL
)
""",
)


class StoredOffer(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    source: Source
    url: str | None
    lu_le: str  # AAAA-MM-JJ
    sha256: str
    texte: str


class PrivateDatabase:
    """A SQLite file of the plugin under ``var/emploi/``; every call opens and closes it."""

    def __init__(
        self,
        home: Path,
        relative: Path,
        schema: tuple[str, ...],
        unreadable: str,
        unusable: str,
    ) -> None:
        self.home = home
        self.path = home / relative
        self._schema = schema
        self._unreadable = unreadable
        self._unusable = unusable

    @contextlib.contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """The database, opened only once it is shown to be the regular file just checked; a
        SQLite error (a corrupt file, or not a database) becomes a ``StorageError``."""
        private_folder(self.home, self.path.parent)
        refuse_links(self.home, self.path)
        try:
            create_new(self.path, b"")
        except FileExistsError:
            pass  # the database is already there: it is checked below
        except OSError:  # Windows: a folder in its place refuses the creation itself
            raise StorageError(self._unusable) from None
        checked = self._checked_file()
        try:
            connection = sqlite3.connect(self.path)
        except sqlite3.Error:
            raise StorageError(self._unreadable) from None
        try:
            # SQLite opens the file in connect (a test holds it): nothing was swapped in before
            # it did. Left: a swap and a swap back between connect and this check, or of a
            # parent folder, which needs write access to the 0700 folders (ADR-080).
            _same_file(self.path, checked, self._unusable)
            with connection:
                for statement in self._schema:
                    connection.execute(statement)
                yield connection
        except sqlite3.Error:
            raise StorageError(self._unreadable) from None
        finally:
            connection.close()

    def _checked_file(self) -> os.stat_result:
        """The file, opened without following a link (``O_NOFOLLOW`` where the system has it)
        and checked to be the regular file at its path; set to 0600 through that descriptor."""
        try:
            descriptor = os.open(self.path, os.O_RDWR | NO_FOLLOW)
        except OSError:  # a link (ELOOP), a folder, a file one cannot open
            raise StorageError(self._unusable) from None
        try:
            opened = os.fstat(descriptor)
            _same_file(self.path, opened, self._unusable)
            os.chmod(descriptor if os.chmod in os.supports_fd else self.path, FILE_MODE)
        finally:
            os.close(descriptor)
        return opened

    def _absent(self) -> bool:
        """No database yet: a read creates nothing (``cv_offre`` only computes)."""
        refuse_links(self.home, self.path)
        return not self.path.exists()


class OfferStore(PrivateDatabase):
    """The offers of ``home``."""

    def __init__(self, home: Path) -> None:
        super().__init__(home, OFFERS_FILE, _SCHEMA, UNREADABLE, UNUSABLE)

    def add(self, text: str, source: Source, url: str | None, read_on: str) -> StoredOffer:
        """The offer of ``text``: stored if new, as first stored otherwise; either way, the day
        is an event of the offer (ADR-081)."""
        key = offer_id(text)
        with self._connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO offres VALUES (?, ?, ?, ?, ?, ?)",
                (key, source, url, read_on, content_digest(text), text),
            )
            db.execute(
                "INSERT INTO offres_evenements VALUES (?, ?) "
                "ON CONFLICT(id) DO UPDATE SET le = max(le, excluded.le)",
                (key, read_on),
            )
            row = db.execute(_SELECT + " WHERE id = ?", (key,)).fetchone()
        return _offer(row)

    def get(self, key: str) -> StoredOffer | None:
        if self._absent():
            return None
        with self._connect() as db:
            row = db.execute(_SELECT + " WHERE id = ?", (key,)).fetchone()
        return None if row is None else _offer(row)

    def recent(self) -> tuple[list[StoredOffer], int]:
        """The latest offers read (``MAX_LISTED`` at most) and how many there are."""
        if self._absent():
            return [], 0
        with self._connect() as db:
            (total,) = db.execute("SELECT COUNT(*) FROM offres").fetchone()
            rows = db.execute(
                _SELECT + " ORDER BY lu_le DESC, id LIMIT ?",
                (MAX_LISTED,),
            ).fetchall()
        return [_offer(row) for row in rows], int(total)

    def expired(self, cutoff: str, kept: frozenset[str]) -> list[str]:
        """The offers whose last event (first reading, given again) came before ``cutoff``
        (``AAAA-MM-JJ``), but those in ``kept``: an application still kept answers them."""
        if self._absent():
            return []
        with self._connect() as db:
            rows = db.execute(
                "SELECT o.id, max(o.lu_le, coalesce(e.le, o.lu_le)) FROM offres o "
                "LEFT JOIN offres_evenements e ON e.id = o.id ORDER BY o.id"
            ).fetchall()
        return [key for key, last in rows if last < cutoff and key not in kept]

    def delete(self, keys: list[str]) -> None:
        with self._connect() as db:
            for key in keys:
                db.execute("DELETE FROM offres WHERE id = ?", (key,))
                db.execute("DELETE FROM offres_evenements WHERE id = ?", (key,))


def _same_file(path: Path, opened: os.stat_result, unusable: str = UNUSABLE) -> None:
    """``path`` is, without following a link, the regular file ``opened``, and its only name: a
    hard link would share the user's offers with a file elsewhere (second review of PR2)."""
    here = os.lstat(path)
    if (
        not stat.S_ISREG(here.st_mode)
        or here.st_nlink != 1
        or (here.st_dev, here.st_ino) != (opened.st_dev, opened.st_ino)
    ):
        raise StorageError(unusable)


def _offer(row: tuple[str, ...]) -> StoredOffer:
    key, source, url, read_on, digest, text = row
    return StoredOffer(
        id=key,
        source=source,
        url=url,
        lu_le=read_on,
        sha256=digest,
        texte=text,  # type: ignore[arg-type]
    )


__all__ = ["MAX_LISTED", "OFFERS_FILE", "OfferStore", "PrivateDatabase", "StoredOffer"]

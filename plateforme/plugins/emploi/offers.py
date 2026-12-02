"""Where the ``offres`` tool keeps the offers the user gave: ``var/emploi/offres.db`` (ADR-080).

SQLite, under the rules of the plugin's other files (``plugins/emploi/storage.py``): the folders
are the user's alone (0700), the database file is created 0600 before SQLite opens it (SQLite
gives its journal the database's mode), and no component from ``var/`` to the file may be a
link. Each offer is kept with its text, its source (``coller`` or ``lien``), the address the
user gave, the day it was read (``lu_le``) and the SHA-256 of its lines; the same offer given
twice is one row, kept as first read. The rules read it again at each call
(``core/emploi/offer.py``), so nothing derived from it can drift from its text.

How long an offer is kept is the user's decision (A_DEFINIR, B371; by default 12 months after
the last event, enforced in PR3).
"""

from __future__ import annotations

import contextlib
import os
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from core.emploi.offer import content_digest, offer_id
from core.emploi.profile import OUTPUT_DIR
from plugins.emploi.storage import FILE_MODE, create_new, private_folder, refuse_links

OFFERS_FILE = OUTPUT_DIR.parent / "offres.db"
MAX_LISTED = 50
Source = Literal["coller", "lien"]
_SELECT = "SELECT id, source, url, lu_le, sha256, texte FROM offres"
_SCHEMA = """
CREATE TABLE IF NOT EXISTS offres (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    url TEXT,
    lu_le TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    texte TEXT NOT NULL
)
"""


class StoredOffer(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    source: Source
    url: str | None
    lu_le: str  # AAAA-MM-JJ
    sha256: str
    texte: str


class OfferStore:
    """The offers of ``home``; every call opens and closes the database."""

    def __init__(self, home: Path) -> None:
        self.home = home
        self.path = home / OFFERS_FILE

    @contextlib.contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        private_folder(self.home, self.path.parent)
        refuse_links(self.home, self.path)
        with contextlib.suppress(FileExistsError):
            create_new(self.path, b"")
        os.chmod(self.path, FILE_MODE)
        connection = sqlite3.connect(self.path)
        try:
            with connection:
                connection.execute(_SCHEMA)
                yield connection
        finally:
            connection.close()

    def add(self, text: str, source: Source, url: str | None, read_on: str) -> StoredOffer:
        """The offer of ``text``: stored if new, as first stored otherwise."""
        key = offer_id(text)
        with self._connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO offres VALUES (?, ?, ?, ?, ?, ?)",
                (key, source, url, read_on, content_digest(text), text),
            )
            row = db.execute(_SELECT + " WHERE id = ?", (key,)).fetchone()
        return _offer(row)

    def _absent(self) -> bool:
        """No database yet: a read creates nothing (``cv_offre`` only computes)."""
        refuse_links(self.home, self.path)
        return not self.path.exists()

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


__all__ = ["MAX_LISTED", "OFFERS_FILE", "OfferStore", "StoredOffer"]

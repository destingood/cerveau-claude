"""Unix modes of what the emploi cv tool writes (review of PR1): folders 0700, files 0600, whatever
the umask. Unix only: kept here, outside the plugin's folder, so that Windows, where it is skipped,
does not count its lines as uncovered in the coverage gate (CI windows-latest, PR #49)."""

from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path

import pytest

from plugins.emploi.offers import OFFERS_FILE
from plugins.emploi.storage import KEY_FILE
from plugins.emploi.tests.test_emploi_server import call, compact
from plugins.emploi.tests.test_emploi_storage import home  # noqa: F401 - the fixture


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


@pytest.mark.skipif(sys.platform == "win32", reason="droits Unix")
def test_folders_are_0700_and_files_0600_whatever_the_umask(home: Path) -> None:  # noqa: F811
    previous = os.umask(0)
    try:
        data = json.loads(compact(call(home, "cv", {"document": "cv_ats"})))
    finally:
        os.umask(previous)
    pdf = home / data["fichiers"][0]["chemin"]
    assert mode(pdf) == 0o600
    assert mode(home / KEY_FILE) == 0o600
    for folder in (pdf.parent, pdf.parent.parent, home / "var" / "emploi"):
        assert mode(folder) == 0o700, folder


@pytest.mark.skipif(sys.platform == "win32", reason="droits Unix")
def test_the_offers_database_is_0600_whatever_the_umask(home: Path) -> None:  # noqa: F811
    """ADR-080: the offers the user gave are his alone, as the CV is."""
    previous = os.umask(0)
    try:
        call(home, "offres", {"mode": "coller", "texte": "Vendeur\nEntreprise : Boutique Fictive"})
    finally:
        os.umask(previous)
    assert mode(home / OFFERS_FILE) == 0o600
    assert mode(home / "var" / "emploi") == 0o700


@pytest.mark.skipif(sys.platform == "win32", reason="O_NOFOLLOW et droits Unix")
def test_a_link_planted_after_the_check_is_not_followed(
    home: Path,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review of PR2: a link that appears between the check of the path and its opening is not
    followed: neither the chmod nor SQLite reaches the file it points to."""
    import plugins.emploi.offers as offers

    target = tmp_path / "ailleurs.db"
    target.write_bytes(b"")
    target.chmod(0o644)
    (home / OFFERS_FILE).parent.mkdir(parents=True, exist_ok=True)
    (home / OFFERS_FILE).symlink_to(target)
    monkeypatch.setattr(offers, "refuse_links", lambda home, path: None)  # the race, won
    result = call(home, "offres", {"mode": "coller", "texte": "Vendeur\nEntreprise : Fictive"})
    assert result.is_error
    shown = " ".join(getattr(block, "text", "") for block in result.content)
    assert "fichier des offres inutilisable" in shown
    assert mode(target) == 0o644 and target.read_bytes() == b""


@pytest.mark.skipif(not Path("/proc/self/fd").is_dir(), reason="/proc (Linux)")
def test_sqlite_holds_the_file_once_connected(tmp_path: Path) -> None:
    """Second review of PR2: the offers store checks the file again right after
    ``sqlite3.connect``; that check covers what SQLite reads only if SQLite opens the file in
    ``connect``, not at its first statement. This holds the assumption."""
    import sqlite3

    path = tmp_path / "offres.db"
    path.write_bytes(b"")
    connection = sqlite3.connect(path)
    try:
        fds = Path("/proc/self/fd")
        held = {(fds / fd).resolve() for fd in os.listdir(fds) if (fds / fd).exists()}
        assert path.resolve() in held
    finally:
        connection.close()


@pytest.mark.skipif(sys.platform == "win32", reason="droits Unix")
def test_the_applications_their_emails_and_folders_are_private(home: Path) -> None:  # noqa: F811
    """Review of PR3 (ADR-081): candidatures.db and each .eml 0600, their folders 0700, whatever
    the umask."""
    from plugins.emploi.applications import APPLICATIONS_DIR, APPLICATIONS_FILE
    from plugins.emploi.tests.test_emploi_applications import created, eml
    from plugins.emploi.tests.test_emploi_offers import data

    previous = os.umask(0)
    try:
        key = created(home)
        written = home / data(eml(home, key))["courriel"]["chemin"]
    finally:
        os.umask(previous)
    assert mode(home / APPLICATIONS_FILE) == 0o600
    assert written.suffix == ".eml" and mode(written) == 0o600
    for folder in (written.parent, home / APPLICATIONS_DIR, home / "var" / "emploi"):
        assert mode(folder) == 0o700, folder


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links need a privilege on Windows")
def test_the_purge_never_follows_a_link_in_place_of_an_applications_folder(
    home: Path,  # noqa: F811
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """Review of PR3: an application past its retention whose folder is a link to elsewhere:
    the purge refuses (no path named) and deletes nothing there; every emploi tool is refused
    until it is fixed, so the retention is never skipped."""
    from plugins.emploi.applications import APPLICATIONS_DIR, ApplicationStore
    from plugins.emploi.tests.test_emploi_applications import at, created, eml
    from plugins.emploi.tests.test_emploi_offers import data, tool

    old = at("2025-11-20")
    key = created(home)
    ApplicationStore(home).touch(key, "2025-11-20")
    data(eml(home, key, clock=old))
    folder = home / APPLICATIONS_DIR / key
    for path in folder.iterdir():
        path.unlink()
    folder.rmdir()
    elsewhere = tmp_path_factory.mktemp("ailleurs")
    (elsewhere / "garde.eml").write_bytes(b"garde-moi")
    folder.symlink_to(elsewhere, target_is_directory=True)
    result = tool(home, "profil", {}, clock=at("2026-11-21"))
    shown = " ".join(getattr(block, "text", "") for block in result.content)
    assert result.is_error and "lien symbolique refusé" in shown
    assert str(elsewhere) not in shown and str(home) not in shown
    assert (elsewhere / "garde.eml").read_bytes() == b"garde-moi"
    assert ApplicationStore(home).get(key) is not None  # nothing purged past the link


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links need a privilege on Windows")
def test_the_erase_never_follows_a_junction(
    home: Path,  # noqa: F811
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review of PR3: a Windows junction is no symbolic link to ``is_symlink``: played here by a
    link that only ``is_junction`` reports. The erase removes it, never what it leads to, and
    counts nothing behind it."""
    from plugins.emploi.applications import APPLICATIONS_DIR
    from plugins.emploi.retention import Purged, erase

    elsewhere = tmp_path_factory.mktemp("ailleurs")
    (elsewhere / "cand-x").mkdir()
    (elsewhere / "cand-x" / "candidature.eml").write_bytes(b"garde-moi")
    junction = home / APPLICATIONS_DIR
    junction.parent.mkdir(parents=True, exist_ok=True)
    junction.symlink_to(elsewhere, target_is_directory=True)
    monkeypatch.setattr(Path, "is_symlink", lambda self: False)
    monkeypatch.setattr(Path, "is_junction", lambda self: self == junction, raising=False)
    assert erase(home) == Purged(offres=0, candidatures=0, courriels=0)
    monkeypatch.undo()
    assert not junction.is_symlink() and not junction.exists()
    assert (elsewhere / "cand-x" / "candidature.eml").read_bytes() == b"garde-moi"

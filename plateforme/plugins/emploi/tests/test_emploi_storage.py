"""Where and how the cv tool writes (review of PR1): private modes, no link followed anywhere from
var/ down to the file, and digests keyed by a local key, so that no output confirms a guess."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path
from typing import Any

import pytest

from core.emploi.profile import PROFILE_PATH
from plugins.emploi import storage
from plugins.emploi.storage import (
    KEY_FILE,
    StorageError,
    keyed,
    local_key,
    private_folder,
    refuse_links,
    write_private,
)
from plugins.emploi.tests.test_emploi_server import EXAMPLE, ROOT, call, compact, error_text

POSIX = sys.platform != "win32"


def can_link() -> bool:
    """Whether this system lets a test create a symbolic link (Windows may not)."""
    with tempfile.TemporaryDirectory() as folder:
        try:
            (Path(folder) / "lien").symlink_to(folder, target_is_directory=True)
        except OSError:  # pragma: no cover - Windows without the privilege
            return False
    return True


LINKS = pytest.mark.skipif(not can_link(), reason="liens symboliques impossibles ici")


@pytest.fixture
def home(tmp_path: Path) -> Path:
    shutil.copytree(ROOT / "config", tmp_path / "config")
    (tmp_path / PROFILE_PATH).parent.mkdir(parents=True)
    shutil.copy(EXAMPLE, tmp_path / PROFILE_PATH)
    return tmp_path


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


@pytest.mark.skipif(not POSIX, reason="droits Unix")
def test_folders_are_0700_and_files_0600_whatever_the_umask(home: Path) -> None:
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


def test_the_digests_are_keyed_by_the_local_key(home: Path) -> None:
    """No SHA-256 of identity-bearing bytes: the folder and the PDF's digest change with the
    local key, so that a guessed profile cannot be confirmed from them."""
    first = json.loads(compact(call(home, "cv", {"document": "cv_ats"})))
    written = first["fichiers"][0]
    pdf = (home / written["chemin"]).read_bytes()
    key = (home / KEY_FILE).read_bytes()
    assert len(key) == 32
    assert written["empreinte"] == keyed(key, pdf)
    assert hashlib.sha256(pdf).hexdigest() not in json.dumps(first)
    again = json.loads(compact(call(home, "cv", {"document": "cv_ats"})))
    assert again == first  # the same key: the same folder, the same digest
    (home / KEY_FILE).unlink()
    other = json.loads(compact(call(home, "cv", {"document": "cv_ats"})))
    assert other["dossier"] != first["dossier"]
    assert other["fichiers"][0]["empreinte"] != written["empreinte"]


def test_a_broken_local_key_is_refused(home: Path) -> None:
    (home / KEY_FILE).parent.mkdir(parents=True, exist_ok=True)
    (home / KEY_FILE).write_bytes(b"court")
    assert "clé locale illisible" in error_text(call(home, "cv", {"document": "cv_ats"}))


def test_a_key_made_meanwhile_is_kept(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real = storage._create

    def raced(path: Path, data: bytes) -> None:
        real(path, b"k" * 32)  # another call wrote the key first
        raise FileExistsError

    monkeypatch.setattr(storage, "_create", raced)
    assert local_key(home) == b"k" * 32


def test_a_folder_outside_var_emploi_is_refused(home: Path) -> None:
    with pytest.raises(StorageError, match="hors de var/emploi"):
        private_folder(home, home / "var" / "audit")


@pytest.mark.parametrize("place", ["var", "var/emploi", "var/emploi/sorties"])
def test_a_link_on_any_component_is_refused(
    home: Path, monkeypatch: pytest.MonkeyPatch, place: str
) -> None:
    """Simulated, so that it runs where links need a privilege; the real ones are below."""
    linked = home / place
    real = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda path: path == linked or real(path))
    assert "lien symbolique refusé" in error_text(call(home, "cv", {"document": "cv_ats"}))


def test_a_link_planted_while_the_folders_are_made_is_refused(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[Path] = []
    real = storage.refuse_links

    def second_time(root: Path, path: Path) -> None:
        calls.append(path)
        if len(calls) == 2:
            raise StorageError(storage.LINK_REFUSED)
        real(root, path)

    monkeypatch.setattr(storage, "refuse_links", second_time)
    with pytest.raises(StorageError, match="lien symbolique"):
        private_folder(home, home / "var" / "emploi" / "sorties" / "x")


@LINKS
def test_a_real_link_to_another_folder_is_refused(home: Path, tmp_path_factory: Any) -> None:
    elsewhere = tmp_path_factory.mktemp("ailleurs")
    (home / "var" / "emploi" / "sorties").symlink_to(elsewhere, target_is_directory=True)
    assert "lien symbolique" in error_text(call(home, "cv", {"document": "cv_ats"}))
    assert not list(elsewhere.iterdir())


@LINKS
def test_a_real_link_planted_on_the_target_is_never_followed(
    home: Path, tmp_path_factory: Any
) -> None:
    first = json.loads(compact(call(home, "cv", {"document": "cv_ats"})))
    target = home / first["fichiers"][0]["chemin"]
    victim = tmp_path_factory.mktemp("victime") / "fichier"
    victim.write_text("intact", encoding="utf-8")
    target.unlink()
    target.symlink_to(victim)
    assert "lien symbolique" in error_text(call(home, "cv", {"document": "cv_ats"}))
    assert victim.read_text(encoding="utf-8") == "intact"


def test_a_failed_write_leaves_no_partial_file(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = private_folder(home, home / "var" / "emploi" / "sorties" / "essai")

    def broken(_source: Path, _target: Path) -> None:
        raise OSError("disque plein")

    monkeypatch.setattr(storage.os, "replace", broken)
    with pytest.raises(OSError, match="disque plein"):
        write_private(home, folder / "cv_ats.pdf", b"%PDF")
    assert list(folder.iterdir()) == []


def test_refuse_links_reads_every_component(home: Path) -> None:
    refuse_links(home, home / "var" / "emploi" / "sorties" / "absent" / "cv.pdf")  # nothing yet

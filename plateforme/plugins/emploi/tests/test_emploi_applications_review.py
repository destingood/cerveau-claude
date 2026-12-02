"""Review of PR3 (ADR-081): what an offer or a model could still slip into an application e-mail,
the order of the days the user gives, the day an offer is read, and an e-mail refused before any
file is written. Offers and profile are fictional; no test opens a socket."""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from email import message_from_bytes
from email.policy import default
from pathlib import Path
from typing import Any

import pytest

from core.emploi.offer import parse_offer
from plugins.emploi import retention
from plugins.emploi.applications import APPLICATIONS_DIR, APPLICATIONS_FILE, UNREADABLE
from plugins.emploi.offers import OfferStore
from plugins.emploi.retention import REMEDY, IncompleteErase, Purged, erase, purge_refusal
from plugins.emploi.storage import LINK_REFUSED, StorageError
from plugins.emploi.tests.test_emploi_applications import (
    BODY,
    REMINDER,
    apply,
    at,
    created,
    eml,
    no_identity,
    sent,
    status,
)
from plugins.emploi.tests.test_emploi_offers import data, home, paste, tool
from plugins.emploi.tests.test_emploi_server import error_text
from tests.emploi_offers import OFFER

__all__ = ["home"]  # the fixture
TITLE = "Commercial sédentaire B2B (H/F)"
ENCODED_BCC = "Commercial =?utf-8?q?=0D=0ABcc=3A_espion=40evil.example?= (H/F)"
ENCODED_BIDI = "Commercial =?utf-8?q?=E2=80=AE?= sédentaire"
LONG_LOCAL = "r" * 70 + "@societe-fictive.example"


def nothing_written(home: Path) -> None:
    assert not (home / APPLICATIONS_DIR).exists()
    assert list((home / "var" / "emploi").rglob("*.pdf")) == []


# --- the subject: an RFC 2047 word in the offer's title (finding 1) -----------------------------


def test_an_encoded_word_in_the_offers_title_writes_nothing(home: Path) -> None:
    """The email package would decode « =?utf-8?q?=0D=0ABcc...?= » into a line break in the
    subject: refused, named by its header alone, and neither PDF nor .eml is written (finding 7:
    the e-mail is built before any file)."""
    for title in (ENCODED_BCC, ENCODED_BIDI):
        hostile = OFFER.replace(TITLE, title)
        assert parse_offer(hostile).titre == title  # the offer keeps it as data
        key = created(home, hostile)
        result = eml(home, key)
        text = error_text(result)
        assert "en-tête Subject refusé" in text and "mot encodé" in text
        assert "espion" not in text and "=?" not in text
        no_identity(result)
        nothing_written(home)
        data(apply(home, {"mode": "envoyee", "candidature_id": key, "date": "2026-11-20"}))
        asked = {"mode": "relance_eml", "candidature_id": key, "corps": REMINDER}
        assert "en-tête Subject refusé" in error_text(apply(home, asked))
        nothing_written(home)


# --- the recipient: an address the .eml cannot carry (finding 7) --------------------------------


def test_an_address_the_eml_cannot_carry_leaves_the_recipient_empty(home: Path) -> None:
    """The offer's reader takes a local part of any length; an e-mail address holds 64
    characters at most: To is left empty, as for an offer without an address."""
    key = created(home, OFFER.replace("recrutement@societe-fictive.example", LONG_LOCAL))
    written = data(eml(home, key))["courriel"]
    assert written["destinataire"] is None
    message = message_from_bytes((home / written["chemin"]).read_bytes(), policy=default)
    assert message["To"] == ""
    data(apply(home, {"mode": "envoyee", "candidature_id": key, "date": "2026-11-20"}))
    asked = {"mode": "relance_eml", "candidature_id": key, "corps": REMINDER}
    assert data(apply(home, asked))["courriel"]["destinataire"] is None


# --- the body: links, addresses and domains (finding 2) -----------------------------------------


def test_a_link_or_an_address_in_the_body_writes_nothing(home: Path) -> None:
    key = created(home)
    for line in (
        "Mon portfolio est sur https://evil.example/cv merci.",
        "Répondez à jean.dupont@autre.example merci.",
    ):
        result = eml(home, key, BODY.replace("Mon CV et ma lettre sont joints.", line))
        assert "courriel : adresse web, adresse e-mail ou nom de domaine (lien)" in error_text(
            result
        )
        assert "evil" not in error_text(result) and "dupont" not in error_text(result)
        nothing_written(home)
    data(apply(home, {"mode": "envoyee", "candidature_id": key, "date": "2026-11-20"}))
    asked = {
        "mode": "relance_eml",
        "candidature_id": key,
        "corps": REMINDER + "\nVoir ｅｖｉｌ．ｅｘａｍｐｌｅ",
    }
    assert "(lien)" in error_text(apply(home, asked))
    nothing_written(home)


# --- the days the user gives (finding 5) --------------------------------------------------------


def test_a_status_never_comes_before_the_current_one(home: Path) -> None:
    key = sent(home, "2026-11-10")
    status(home, key, "relance_1", "2026-11-17")
    early = {"mode": "statut", "candidature_id": key, "statut": "relance_2", "date": "2026-11-16"}
    assert "date antérieure au statut actuel (relance_1) : refusée" in error_text(
        apply(home, early)
    )
    status(home, key, "entretien", "2026-11-20")
    refusal = {"mode": "statut", "candidature_id": key, "statut": "refus", "date": "2026-11-19"}
    assert "date antérieure au statut actuel (entretien)" in error_text(apply(home, refusal))
    assert status(home, key, "refus", "2026-11-20")["candidature"]["statut"] == "refus"


def test_a_sending_day_is_never_before_the_retention(home: Path) -> None:
    """The bound is the retention, not the day the offer was read: an application sent before
    the user gave CERVEAU its offer is still recorded."""
    key = created(home)
    old = {"mode": "envoyee", "candidature_id": key, "date": "2025-12-01"}
    assert "date d'envoi antérieure à la durée de conservation (12 mois)" in error_text(
        apply(home, old)
    )
    shown = data(apply(home, old | {"date": "2025-12-02"}))["candidature"]  # 12 months back
    assert (shown["statut"], shown["envoyee_le"]) == ("envoyee", "2025-12-02")


# --- the day an offer is read (finding 6) -------------------------------------------------------


def test_an_offer_is_read_on_the_day_of_paris(home: Path) -> None:
    """At 23:30 UTC on 2 December it is already 3 December in Paris: the offer's day, its
    event day and the applications' days agree."""
    late = lambda: datetime(2026, 12, 2, 23, 30, tzinfo=UTC)  # noqa: E731
    offer = data(tool(home, "offres", {"mode": "coller", "texte": OFFER}, clock=late))["offre"]
    assert offer["lu_le"] == "2026-12-03"
    store = OfferStore(home)
    assert store.expired("2026-12-03", frozenset()) == []  # its last event: the 3rd, not the 2nd
    assert store.expired("2026-12-04", frozenset()) == [offer["id"]]
    key = data(apply(home, {"mode": "creer", "offre_id": offer["id"]}, clock=late))
    assert key["candidature"]["cree_le"] == "2026-12-03"
    early = data(tool(home, "offres", {"mode": "coller", "texte": OFFER}, clock=at("2026-12-04")))
    assert early["offre"]["lu_le"] == "2026-12-03"  # kept as first read


# --- the description: delays and retention are the configuration's (finding 8) ------------------


def test_the_description_gives_the_configured_delays_as_defaults() -> None:
    """config/emploi.yaml may change the delays and the retention: the description names them as
    its defaults, and they are the shipped configuration's."""
    from core.config import load_config
    from plugins.emploi.server import DESCRIPTIONS
    from plugins.emploi.tests.test_emploi_server import ROOT

    text = DESCRIPTIONS["candidatures"]
    assert "délais de config/emploi.yaml, par défaut J+7 puis J+14 après l'envoi" in text
    assert "après la durée de config/emploi.yaml (12 mois par défaut)" in text
    assert "effacées 12 mois après" not in text
    emploi = load_config(ROOT / "config").emploi
    assert (emploi.relances.premiere_jours, emploi.relances.seconde_jours) == (7, 14)
    assert emploi.conservation.mois == 12


# --- a purge the system stops (finding 3) and an erase stopped half-way (finding 9) -------------


def _expired(home: Path) -> str:
    """An application with its .eml, last touched on 2025-11-20: purged from 2026-11-21 on."""
    old = at("2025-11-20")
    offer = paste(home)
    key = data(apply(home, {"mode": "creer", "offre_id": offer}, clock=old))["candidature"]["id"]
    data(eml(home, key, clock=old))
    return str(key)


@pytest.mark.parametrize("error", [PermissionError, IsADirectoryError])
def test_a_purge_the_system_stops_is_a_refusal_with_the_way_out(
    home: Path, monkeypatch: pytest.MonkeyPatch, error: type[OSError]
) -> None:
    """An .eml made read-only or held open (Windows): every tool refuses with a message naming
    no path and giving the way out, instead of an opaque error; the retention is never skipped,
    and once the file can go the purge runs."""
    key = _expired(home)
    folder = home / APPLICATIONS_DIR / key

    def stuck(path: Any, *args: Any, **kwargs: Any) -> None:
        raise error("refus simulé", str(path))

    monkeypatch.setattr(retention.shutil, "rmtree", stuck)
    later = at("2026-11-21")
    for name, arguments in (("profil", {}), ("offres", {"mode": "lister"})):
        text = error_text(tool(home, name, arguments, clock=later))
        assert ": conservation impossible : le système a refusé" in text, text
        assert f"({error.__name__})" in text and REMEDY in text
        assert str(home) not in text and key not in text
    text = error_text(apply(home, {"mode": "lister"}, clock=later))
    assert ": conservation impossible : le système a refusé" in text
    assert folder.is_dir()  # nothing went: the call stopped before anything else
    monkeypatch.undo()
    assert not tool(home, "profil", {}, clock=later).is_error
    assert not folder.exists()


def test_a_spoiled_database_met_by_the_purge_points_to_the_erase(home: Path) -> None:
    path = home / APPLICATIONS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"pas une base SQLite, " * 50)
    text = error_text(tool(home, "profil", {}))
    assert text.endswith(f": {UNREADABLE} ; {REMEDY}")
    assert purge_refusal(StorageError(LINK_REFUSED)) == LINK_REFUSED  # the erase refuses it too


def test_an_erase_stopped_half_way_says_what_was_to_go(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = created(home)
    data(eml(home, key))

    def stuck(path: Any, *args: Any, **kwargs: Any) -> None:
        raise PermissionError("refus simulé", str(path))

    monkeypatch.setattr(retention.shutil, "rmtree", stuck)
    with pytest.raises(IncompleteErase) as stopped:
        erase(home)
    assert stopped.value.planned == Purged(offres=1, candidatures=1, courriels=1)
    assert stopped.value.removed == 2  # both databases went, the e-mails' folder did not
    assert stopped.value.error == "PermissionError"
    assert str(home) not in str(stopped.value)
    assert (home / APPLICATIONS_DIR / key).is_dir()


def test_an_erase_stopped_before_anything_went_is_the_system_error(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    created(home)

    def stuck(path: Path, *args: Any, **kwargs: Any) -> None:
        raise PermissionError("refus simulé")

    monkeypatch.setattr(Path, "unlink", stuck)
    with pytest.raises(PermissionError):
        erase(home)
    assert (home / APPLICATIONS_FILE).is_file()


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links need a privilege on Windows")
def test_the_erase_never_follows_a_junction(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Windows junction is no symbolic link to ``is_symlink``: played here by a link that only
    ``is_junction`` reports. The erase removes it, never what it leads to, and counts nothing
    behind it."""
    elsewhere = tmp_path / "ailleurs"
    (elsewhere / "cand-x").mkdir(parents=True)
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


def test_the_erase_counts_no_e_mail_behind_a_junction(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = created(home)
    data(eml(home, key))
    inner = home / APPLICATIONS_DIR / key
    monkeypatch.setattr(retention, "is_link", lambda path: path == inner)
    assert erase(home) == Purged(offres=1, candidatures=1, courriels=0)

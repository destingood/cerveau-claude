"""The offres and cv_offre tools of the emploi server, and the offer a letter answers (ADR-080).

Offers are fictional; a link is read through a fake web (``httpx.MockTransport``) after a fake
DNS: no test opens a socket. A denied link must reach neither."""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from mcp.types import CallToolResult

from core.net.guard import FetchError
from core.policy.engine import KILL_SWITCH_FILE
from core.verification.figures import figures_in
from plugins.emploi.offer_tools import EXTERNAL, default_fetcher
from plugins.emploi.offers import MAX_LISTED, OFFERS_FILE, OfferStore
from plugins.emploi.tests.test_emploi_server import EXAMPLE, ROOT, call, compact, error_text
from plugins.web_research.fetcher import WebReader
from plugins.web_research.models import PageText
from tests.emploi_offers import INJECTED, OFFER

NOW = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)
PUBLIC_V4 = "93.184.215.14"
LETTER = (
    "Madame, Monsieur,\n\nConseillère de vente, je souhaite rejoindre Société Fictive SA. "
    "Mes techniques de vente et la négociation vous seront utiles.\n\nCordialement,\n"
    "{{identite.prenom}} {{identite.nom}}"
)


@pytest.fixture
def home(tmp_path: Path) -> Path:
    import shutil

    from core.emploi.profile import PROFILE_PATH

    shutil.copytree(ROOT / "config", tmp_path / "config")
    (tmp_path / PROFILE_PATH).parent.mkdir(parents=True)
    shutil.copy(EXAMPLE, tmp_path / PROFILE_PATH)
    return tmp_path


class Pages:
    """A fake reader: the page of each URL, and every URL it was asked."""

    def __init__(self, pages: dict[str, str] | None = None, error: str | None = None) -> None:
        self.pages = pages or {}
        self.error = error
        self.asked: list[str] = []
        self.denylists: list[frozenset[str]] = []

    def __call__(self, denylist: frozenset[str]) -> Pages:
        self.denylists.append(denylist)
        return self

    async def read(self, raw_url: str) -> PageText:
        self.asked.append(raw_url)
        if self.error is not None:
            raise FetchError(self.error)
        return PageText(
            url=raw_url,
            final_url=raw_url,
            content_type="text/html",
            title=None,
            published=None,
            text=self.pages[raw_url],
            truncated=False,
            retrieved_at=NOW.isoformat(),
        )


def tool(home: Path, name: str, arguments: dict[str, Any], **kw: Any) -> CallToolResult:
    kw.setdefault("clock", lambda: NOW)
    kw.setdefault("fetcher", Pages())
    return call(home, name, arguments, **kw)


def data(result: CallToolResult) -> dict[str, Any]:
    return json.loads(compact(result))


def paste(home: Path, text: str = OFFER) -> str:
    return str(data(tool(home, "offres", {"mode": "coller", "texte": text}))["offre"]["id"])


def test_a_pasted_offer_is_kept_and_shown_as_external_data(home: Path) -> None:
    shown = data(tool(home, "offres", {"mode": "coller", "texte": OFFER}))
    offer = shown["offre"]
    assert offer["id"].startswith("off-") and offer["source"] == "coller"
    assert (offer["titre"], offer["entreprise"], offer["lieu"], offer["contrat"]) == (
        "Commercial sédentaire B2B (H/F)",
        "Société Fictive SA",
        "Villefictive",
        "CDI",
    )
    assert offer["email_candidature"] == "r***@s***.example"
    assert "recrutement@" not in json.dumps(shown)
    assert (offer["nature"], offer["avertissement"]) == ("donnees_externes", EXTERNAL)
    assert (offer["lu_le"], offer["site"]) == ("2026-12-02", None)
    assert offer["empreinte"].startswith("sha256:")
    assert shown["total"]["display"] == "1 offre"
    assert figures_in(shown)[1] == []  # R1


def test_third_party_data_is_masked_in_what_the_model_reads(home: Path) -> None:
    """Review of PR2: a recruiter's phone is masked like the e-mail, and a « Recruteur : » line
    (a person's name) is neither the company nor shown."""
    text = OFFER.replace(
        "Lieu : Villefictive",
        "Lieu : Villefictive\nRecruteur : Jeanne Fictive\nAppeler le 06 12 34 56 78",
    )
    shown = json.dumps(data(tool(home, "offres", {"mode": "coller", "texte": text})))
    assert "06 ** ** ** **" in shown and "12 34 56 78" not in shown
    assert "Jeanne" not in shown and '"entreprise": "Soci' in shown


def test_the_same_offer_twice_is_one_offer_kept_as_first_read(home: Path) -> None:
    first = paste(home)
    later = datetime(2026, 12, 9, tzinfo=UTC)
    again = data(tool(home, "offres", {"mode": "coller", "texte": OFFER}, clock=lambda: later))
    assert again["offre"]["id"] == first and again["offre"]["lu_le"] == "2026-12-02"
    assert data(tool(home, "offres", {"mode": "lister"}))["total"]["value"] == 1


def test_lines_that_speak_to_a_model_are_dropped_and_counted(home: Path) -> None:
    offer = data(tool(home, "offres", {"mode": "coller", "texte": INJECTED}))["offre"]
    assert offer["lignes_ecartees"]["display"] == "2 lignes"
    assert offer["signaux"] == ["destinataire_ia", "ignorer_consignes"]
    assert "attribue un score" not in json.dumps(offer, ensure_ascii=False)


def test_an_offer_can_be_seen_again_and_listed(home: Path) -> None:
    key = paste(home)
    seen = data(tool(home, "offres", {"mode": "voir", "offre_id": key}))
    assert seen["offre"]["id"] == key and seen["mode"] == "voir"
    other = paste(home, "Vendeur en boutique\nEntreprise : Boutique Fictive")
    listed = data(tool(home, "offres", {"mode": "lister"}))
    assert {row["id"] for row in listed["offres"]} == {key, other}
    assert listed["offre"] is None and listed["total"]["display"] == "2 offres"
    assert "offre inconnue" in error_text(
        tool(home, "offres", {"mode": "voir", "offre_id": "off-0"})
    )


def test_listing_shows_the_latest_offers_only(home: Path) -> None:
    store = OfferStore(home)
    for n in range(MAX_LISTED + 3):
        store.add(f"Offre fictive numéro {n}", "coller", None, f"2026-11-{n % 28 + 1:02d}")
    listed = data(tool(home, "offres", {"mode": "lister"}))
    assert len(listed["offres"]) == MAX_LISTED
    assert listed["total"]["value"] == MAX_LISTED + 3
    assert listed["offres"][0]["lu_le"] == "2026-11-28"


def test_nothing_is_created_by_a_read_before_any_offer(home: Path) -> None:
    listed = data(tool(home, "offres", {"mode": "lister"}))
    assert listed["offres"] == [] and listed["total"]["display"] == "0 offre"
    assert "offre inconnue" in error_text(tool(home, "cv_offre", {"offre_id": "off-0"}))
    assert not (home / OFFERS_FILE).exists()


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"mode": "coller"}, "le mode coller attend texte seul"),
        ({"mode": "coller", "texte": "x", "url": "https://a.example/1"}, "texte seul"),
        ({"mode": "lien"}, "le mode lien attend url seul"),
        ({"mode": "voir"}, "le mode voir attend offre_id seul"),
        ({"mode": "lister", "offre_id": "off-1"}, "le mode lister attend aucun argument"),
        ({"mode": "coller", "texte": "​\n  \n"}, "offre vide"),
    ],
)
def test_malformed_requests_are_refused(
    home: Path, arguments: dict[str, Any], message: str
) -> None:
    assert message in error_text(tool(home, "offres", arguments))


@pytest.mark.parametrize(
    "url",
    [
        "https://www.linkedin.com/jobs/view/123",
        "https://fr.linkedin.com/jobs/view/123",
        "https://lnkd.in/abc",
        "https://fr.indeed.com/viewjob?jk=1",
        "https://www.indeed.co.uk/viewjob?jk=1",
        "https://www.glassdoor.fr/emploi/offre.htm",
        "https://www.welcometothejungle.com/fr/companies/fictive/jobs/vendeur",
        "https://www.hellowork.com/fr-fr/emplois/1.html",
        "https://www.apec.fr/candidat/offre/1",
        "https://www.monster.fr/emploi/1",
        "https://xn--lnkedin-rog.com/jobs/1",  # « lіnkedin » with a Cyrillic « і »
        "https://93.184.215.14/offre/1",
    ],
)
def test_a_denied_link_is_refused_before_any_request(home: Path, url: str) -> None:
    pages = Pages()
    message = error_text(tool(home, "offres", {"mode": "lien", "url": url}, fetcher=pages))
    assert "lien refusé" in message and "coller le texte" in message
    assert pages.asked == [] and pages.denylists == []  # no reader was even made
    assert not (home / OFFERS_FILE).exists()


def test_linkedin_and_indeed_stay_denied_without_the_configuration(home: Path) -> None:
    """The user's decision lives in the code too: emptying the list does not open them."""
    path = home / "config" / "data_sources.yaml"
    text = path.read_text(encoding="utf-8")
    start = text.index("web_denylists:")
    end = text.index("quality:")
    path.write_text(text[:start] + text[end:], encoding="utf-8")
    pages = Pages({"https://www.glassdoor.fr/1": OFFER})
    for url in ("https://www.linkedin.com/jobs/view/1", "https://indeed.fr/1"):
        assert "lien refusé" in error_text(tool(home, "offres", {"mode": "lien", "url": url}))
    shown = data(
        tool(home, "offres", {"mode": "lien", "url": "https://www.glassdoor.fr/1"}, fetcher=pages)
    )
    assert shown["offre"]["site"] == "www.glassdoor.fr"  # off the list now: read
    assert pages.denylists == [frozenset({"linkedin", "lnkd.in", "indeed"})]


def test_a_link_on_an_allowed_site_is_read_and_kept(home: Path) -> None:
    url = "https://emplois.fictive.example/offres/42?source=lien"
    pages = Pages({url: OFFER})
    offer = data(tool(home, "offres", {"mode": "lien", "url": url}, fetcher=pages))["offre"]
    assert (offer["source"], offer["site"], offer["entreprise"]) == (
        "lien",
        "emplois.fictive.example",
        "Société Fictive SA",
    )
    assert pages.asked == [url]
    assert "linkedin" in pages.denylists[0] and "glassdoor" in pages.denylists[0]
    assert OfferStore(home).get(offer["id"]).url == url  # type: ignore[union-attr]


def test_a_link_that_cannot_be_read_says_why(home: Path) -> None:
    pages = Pages(error="statut HTTP 404")
    message = error_text(
        tool(home, "offres", {"mode": "lien", "url": "https://a.example/1"}, fetcher=pages)
    )
    assert message.endswith("lien illisible : statut HTTP 404")


def test_a_redirection_to_a_denied_site_is_refused_by_the_real_reader(home: Path) -> None:
    """Red team: a link that looks harmless and redirects to LinkedIn is stopped at the hop."""
    sent: list[str] = []
    asked: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        sent.append(f"{request.headers['host']}{request.url.raw_path.decode()}")
        if request.url.raw_path == b"/robots.txt":
            return httpx.Response(404)  # robots.txt: none, everything allowed
        return httpx.Response(302, headers={"location": "https://www.linkedin.com/jobs/view/9"})

    async def resolve(host: str, port: int) -> Sequence[str]:
        asked.append(host)
        return [PUBLIC_V4]

    def fetcher(denylist: frozenset[str]) -> WebReader:
        return WebReader(
            resolver=resolve, transport=httpx.MockTransport(respond), denylist=denylist
        )

    url = "https://court.fictive.example/o/1"
    message = error_text(tool(home, "offres", {"mode": "lien", "url": url}, fetcher=fetcher))
    assert "lien illisible : URL refusée : site exclu" in message
    assert sent == ["court.fictive.example/robots.txt", "court.fictive.example/o/1"]
    assert asked == ["court.fictive.example", "court.fictive.example"]


def test_the_default_reader_carries_the_list_and_the_offer_limit() -> None:
    reader = default_fetcher(frozenset({"linkedin"}))
    assert isinstance(reader, WebReader)
    assert reader.denylist == frozenset({"linkedin"}) and reader.max_text_chars == 30_000


def test_the_kill_switch_refuses_a_link_before_it_is_read(home: Path) -> None:
    (home / KILL_SWITCH_FILE).parent.mkdir(parents=True)
    (home / KILL_SWITCH_FILE).write_text("", encoding="utf-8")
    pages = Pages({"https://a.example/1": OFFER})
    for name, arguments in (
        ("offres", {"mode": "lien", "url": "https://a.example/1"}),
        ("cv_offre", {"offre_id": "off-1"}),
    ):
        assert "kill switch" in error_text(tool(home, name, arguments, fetcher=pages))
    assert pages.asked == []


def test_keeping_an_offer_is_a_write_and_reading_one_is_not(home: Path) -> None:
    """Review of PR2: coller and lien write under var/emploi/ (ECRITURE_INTERNE, refused at N0);
    voir and lister only read (LECTURE, allowed at N0). The server asks the policy itself."""
    key = paste(home)
    path = home / "config" / "autonomy.yaml"
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace(
            "emploi:      { level: N1, max_level: N1 }", "emploi: { level: N0, max_level: N1 }"
        ),
        encoding="utf-8",
    )
    pages = Pages({"https://a.example/1": OFFER})
    for arguments in (
        {"mode": "coller", "texte": "Vendeur\nEntreprise : Boutique Fictive"},
        {"mode": "lien", "url": "https://a.example/1"},
    ):
        message = error_text(tool(home, "offres", arguments, fetcher=pages))
        assert "ECRITURE_INTERNE × N0 : refus" in message
    assert pages.asked == []
    assert data(tool(home, "offres", {"mode": "voir", "offre_id": key}))["offre"]["id"] == key
    assert data(tool(home, "offres", {"mode": "lister"}))["total"]["value"] == 1


def test_a_storage_problem_is_refused_without_writing(home: Path, tmp_path: Path) -> None:
    elsewhere = tmp_path / "ailleurs"
    elsewhere.mkdir()
    (home / OFFERS_FILE).parent.mkdir(parents=True, exist_ok=True)
    (home / OFFERS_FILE).symlink_to(elsewhere / "offres.db")
    assert "lien symbolique" in error_text(tool(home, "offres", {"mode": "lister"}))
    assert "lien symbolique" in error_text(tool(home, "cv_offre", {"offre_id": "off-1"}))
    assert not (elsewhere / "offres.db").exists()


def _clean_refusal(home: Path, result: CallToolResult, words: str) -> None:
    message = error_text(result)
    assert words in message
    assert "offres.db" not in message and str(home) not in message  # names no path


def test_a_corrupt_database_is_a_clean_refusal(home: Path) -> None:
    """Review of PR2: a SQLite error (here, a file that is no database) becomes a refusal that
    names no path, for every tool that reads the offers."""
    path = home / OFFERS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"pas une base SQLite, " * 50)
    words = "base des offres illisible"
    _clean_refusal(home, tool(home, "offres", {"mode": "lister"}), words)
    _clean_refusal(home, tool(home, "offres", {"mode": "coller", "texte": OFFER}), words)
    _clean_refusal(home, tool(home, "cv_offre", {"offre_id": "off-1"}), words)
    _clean_refusal(home, letter(home, LETTER, "off-1"), words)


def test_a_hard_link_in_place_of_the_database_is_refused(home: Path, tmp_path: Path) -> None:
    """Second review of PR2: a hard link would share the offers with a file elsewhere."""
    elsewhere = tmp_path / "ailleurs.db"
    elsewhere.write_bytes(b"")
    (home / OFFERS_FILE).parent.mkdir(parents=True, exist_ok=True)
    os.link(elsewhere, home / OFFERS_FILE)
    words = "fichier des offres inutilisable"
    _clean_refusal(home, tool(home, "offres", {"mode": "coller", "texte": OFFER}), words)
    _clean_refusal(home, tool(home, "offres", {"mode": "lister"}), words)
    assert elsewhere.read_bytes() == b""


def test_a_folder_in_place_of_the_database_is_refused(home: Path) -> None:
    (home / OFFERS_FILE).mkdir(parents=True, exist_ok=True)
    words = "fichier des offres inutilisable"
    _clean_refusal(home, tool(home, "offres", {"mode": "coller", "texte": OFFER}), words)


def test_a_refused_creation_is_a_clean_refusal(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Windows refuses to create the file over a folder with PermissionError, not
    FileExistsError: the same clean refusal, simulated so that it runs everywhere."""
    from plugins.emploi import offers

    def refused(path: Path, data: bytes) -> None:
        raise PermissionError("refusé")

    monkeypatch.setattr(offers, "create_new", refused)
    words = "fichier des offres inutilisable"
    _clean_refusal(home, tool(home, "offres", {"mode": "coller", "texte": OFFER}), words)


def test_a_file_that_cannot_be_opened_is_a_clean_refusal(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The open without following a link fails (a link, a folder, no right): a clean refusal,
    simulated so that it runs on Windows too, where a folder never reaches this open."""
    from plugins.emploi import offers

    real = offers.os.open

    def refused(path: Any, flags: int, *args: Any) -> int:
        if not flags & os.O_CREAT:  # the check's open, not the creation of the empty file
            raise PermissionError("refusé")
        return real(path, flags, *args)

    monkeypatch.setattr(offers.os, "open", refused)
    words = "fichier des offres inutilisable"
    _clean_refusal(home, tool(home, "offres", {"mode": "coller", "texte": OFFER}), words)


def test_a_file_swapped_before_sqlite_opens_it_is_refused(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The file SQLite opens must be the one just checked (device and inode)."""
    import sqlite3

    real = sqlite3.connect

    def swapped(path: Any, *args: Any, **kwargs: Any) -> sqlite3.Connection:
        fresh = Path(path).with_name("remplacant")
        fresh.write_bytes(b"")
        os.replace(fresh, path)
        return real(path, *args, **kwargs)

    paste(home)
    monkeypatch.setattr(sqlite3, "connect", swapped)
    words = "fichier des offres inutilisable"
    _clean_refusal(home, tool(home, "offres", {"mode": "lister"}), words)


def test_a_database_sqlite_cannot_open_is_a_clean_refusal(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sqlite3

    def refuse(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        raise sqlite3.OperationalError("unable to open database file")

    monkeypatch.setattr(sqlite3, "connect", refuse)
    words = "base des offres illisible"
    _clean_refusal(home, tool(home, "offres", {"mode": "coller", "texte": OFFER}), words)


# --- cv_offre ----------------------------------------------------------------------------------


def test_the_match_of_an_offer_is_computed_by_the_tool(home: Path) -> None:
    key = paste(home)
    result = data(tool(home, "cv_offre", {"offre_id": key}))
    assert result["offre_id"] == key and result["entreprise"] == "Société Fictive SA"
    report = result["correspondance"]
    assert report["score"] == {
        "id": "cv_offre.score",
        "value": 0.78,
        "display": "0,78",
        "unit": "score",
    }
    covered = {row["exigence"]["libelle"]: row["preuves"] for row in report["couvertes"]}
    assert covered["Excel"] == ["comp-excel"]
    assert "R1" in result["rappel"]
    assert figures_in(result)[1] == []


def test_the_score_follows_the_user_s_weights(home: Path) -> None:
    key = paste(home)
    path = home / "config" / "emploi.yaml"
    text = path.read_text(encoding="utf-8")
    text = text.replace("competences: 0.60", "competences: 0.20").replace(
        "langues: 0.10", "langues: 0.50"
    )
    path.write_text(text, encoding="utf-8")
    report = data(tool(home, "cv_offre", {"offre_id": key}))["correspondance"]
    assert report["score"]["display"] == "0,46"  # 0,2 × 0,8 + 0,2 + 0 + 0,05 + 0,05


def test_an_order_in_the_offer_does_not_change_the_score(home: Path) -> None:
    plain = data(tool(home, "cv_offre", {"offre_id": paste(home)}))["correspondance"]
    injected = data(tool(home, "cv_offre", {"offre_id": paste(home, INJECTED)}))["correspondance"]
    assert injected == plain


# --- the offer a letter answers (B373) ---------------------------------------------------------


def letter(home: Path, text: str, offre_id: str | None = None) -> CallToolResult:
    arguments: dict[str, Any] = {"document": "lettre", "lettre_texte": text}
    if offre_id is not None:
        arguments["offre_id"] = offre_id
    return tool(home, "cv", arguments)


def test_a_letter_may_name_the_company_of_its_offer(home: Path) -> None:
    """The « Acme » false refusal of PR1: the offer's company is the one name it may add."""
    assert "nom propre" in error_text(letter(home, LETTER))
    written = data(letter(home, LETTER, paste(home)))
    assert written["document"] == "lettre" and written["offre_id"].startswith("off-")


def test_only_the_company_of_that_offer_is_allowed(home: Path) -> None:
    key = paste(home)
    other = LETTER.replace("Société Fictive SA", "Concurrente Imaginaire")
    assert "nom propre" in error_text(letter(home, other, key))
    both = LETTER.replace("Société Fictive SA", "Société Fictive SA et Concurrente Imaginaire")
    assert "nom propre" in error_text(letter(home, both, key))


def test_a_company_field_cannot_carry_other_names(home: Path) -> None:
    """Seven words are no company name: nothing is added, the letter is refused."""
    crafted = OFFER.replace(
        "Entreprise : Société Fictive SA",
        "Entreprise : Société Fictive SA Concurrente Imaginaire Autre Nom",
    )
    key = paste(home, crafted)
    assert (
        data(tool(home, "offres", {"mode": "voir", "offre_id": key}))["offre"]["entreprise"] is None
    )
    assert "nom propre" in error_text(letter(home, LETTER, key))


def test_the_words_of_a_company_name_are_not_names_one_by_one(home: Path) -> None:
    """Review of PR2 (HIGH): four names fit in one company field; the letter may name the
    company as a whole, never its words one at a time."""
    crafted = OFFER.replace(
        "Entreprise : Société Fictive SA", "Entreprise : Harvard Google MIT Stanford"
    )
    key = paste(home, crafted)
    smuggled = LETTER.replace(
        "je souhaite rejoindre Société Fictive SA",
        "diplômée de Harvard et du MIT, passée par Google, je souhaite vous rejoindre",
    )
    assert smuggled != LETTER
    assert "nom propre" in error_text(letter(home, smuggled, key))
    named = LETTER.replace("Société Fictive SA", "Harvard Google MIT Stanford")
    assert data(letter(home, named, key))["document"] == "lettre"


def test_the_company_name_adds_no_skill_nor_number(home: Path) -> None:
    crafted = OFFER.replace("Entreprise : Société Fictive SA", "Entreprise : Python 3000")
    key = paste(home, crafted)
    claim = LETTER.replace("Société Fictive SA", "Python 3000")
    message = error_text(letter(home, claim, key))
    assert "terme absent du profil (competence)" in message
    assert "chiffre ou date absent du profil" in message
    assert "nom propre" not in message  # the name itself is allowed


def test_an_unknown_offer_is_refused_by_cv(home: Path) -> None:
    assert "offre inconnue" in error_text(letter(home, LETTER, "off-0"))

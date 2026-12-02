"""The candidatures tool of the emploi server (ADR-081): applications followed by rule, the
application e-mail and its reminders written as .eml files and never sent, and the retention of
offers and applications. Offers and profile are fictional; no test opens a socket."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from email import message_from_bytes
from email.policy import default
from pathlib import Path
from typing import Any

import pytest
import yaml
from mcp.types import CallToolResult

from core.audit.chain import AuditJournal
from core.emploi.profile import PROFILE_PATH
from core.policy.engine import KILL_SWITCH_FILE
from core.verification.figures import figures_in
from plugins.emploi.application_tools import NOTHING_SENT
from plugins.emploi.applications import APPLICATIONS_DIR, APPLICATIONS_FILE, ApplicationStore
from plugins.emploi.offers import OFFERS_FILE, OfferStore
from plugins.emploi.retention import Purged, erase, purge
from plugins.emploi.tests.test_emploi_offers import LETTER, data, home, paste, tool
from plugins.emploi.tests.test_emploi_server import IDENTITY_VALUES, error_text
from tests.emploi_offers import OFFER, PLAIN

__all__ = ["home"]  # the fixture
BODY = (
    "Madame, Monsieur,\n"
    "Conseillère de vente, je souhaite rejoindre Société Fictive SA.\n"
    "Mes techniques de vente et la négociation vous seront utiles.\n"
    "Mon CV et ma lettre sont joints."
)
REMINDER = (
    "Madame, Monsieur,\n"
    "Je me permets de revenir vers vous au sujet de ma candidature.\n"
    "Je reste à votre disposition."
)
NOW = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)  # 10:00 in Paris


def at(day: str) -> Any:
    return lambda: datetime.fromisoformat(f"{day}T09:00:00+00:00")


def apply(home: Path, arguments: dict[str, Any], **kw: Any) -> CallToolResult:
    return tool(home, "candidatures", arguments, **kw)


def created(home: Path, text: str = OFFER) -> str:
    offer = paste(home, text)
    return str(data(apply(home, {"mode": "creer", "offre_id": offer}))["candidature"]["id"])


def sent(home: Path, day: str = "2026-11-25") -> str:
    key = created(home)
    data(apply(home, {"mode": "envoyee", "candidature_id": key, "date": day}))
    return key


def status(home: Path, key: str, wanted: str, day: str) -> dict[str, Any]:
    arguments = {"mode": "statut", "candidature_id": key, "statut": wanted, "date": day}
    return data(apply(home, arguments))


def eml(home: Path, key: str, body: str = BODY, clock: Any = None, **kw: Any) -> CallToolResult:
    arguments = {"mode": "eml", "candidature_id": key, "corps": body, "lettre_texte": LETTER}
    return apply(home, arguments | kw, **({} if clock is None else {"clock": clock}))


def no_identity(result: CallToolResult) -> None:
    text = json.dumps(result.structured_content, ensure_ascii=False) + error_text_or_empty(result)
    for value in IDENTITY_VALUES:  # the identity never reaches a model (ADR-078)
        assert value not in text


def error_text_or_empty(result: CallToolResult) -> str:
    return " ".join(getattr(block, "text", "") for block in result.content)


# --- following an application -------------------------------------------------------------------


def test_an_application_is_created_once_per_offer_as_a_draft(home: Path) -> None:
    offer = paste(home)
    first = data(apply(home, {"mode": "creer", "offre_id": offer}))
    again = data(apply(home, {"mode": "creer", "offre_id": offer}))
    assert first == again
    shown = first["candidature"]
    assert shown["id"] == "cand-" + offer.removeprefix("off-")
    assert (shown["statut"], shown["cree_le"], shown["envoyee_le"]) == (
        "brouillon",
        "2026-12-02",
        None,
    )
    assert (shown["titre"], shown["entreprise"]) == (
        "Commercial sédentaire B2B (H/F)",
        "Société Fictive SA",
    )
    assert shown["prochaine_etape"] is None
    assert first["rappel"] == NOTHING_SENT and "Rien n'a été envoyé" in NOTHING_SENT
    assert figures_in(first)[1] == []
    listed = data(apply(home, {"mode": "lister"}))
    assert listed["total"]["display"] == "1 candidature"
    assert [c["id"] for c in listed["candidatures"]] == [shown["id"]]
    seen = data(apply(home, {"mode": "voir", "candidature_id": shown["id"]}))
    assert seen["candidature"] == shown


def test_an_unknown_offer_or_application_is_refused(home: Path) -> None:
    assert "offre inconnue" in error_text(apply(home, {"mode": "creer", "offre_id": "off-1"}))
    assert not (home / APPLICATIONS_FILE).exists()
    unknown = apply(home, {"mode": "voir", "candidature_id": "cand-1"})
    assert "candidature inconnue : la créer d'abord" in error_text(unknown)
    assert not (home / APPLICATIONS_FILE).exists()  # a read creates nothing
    assert data(apply(home, {"mode": "lister"}))["total"]["display"] == "0 candidature"
    assert data(apply(home, {"mode": "a_relancer"}))["a_relancer"] == []


@pytest.mark.parametrize(
    ("arguments", "shape"),
    [
        ({"mode": "creer"}, "offre_id"),
        ({"mode": "creer", "offre_id": "off-1", "date": "2026-12-01"}, "offre_id"),
        ({"mode": "envoyee", "candidature_id": "cand-1"}, "candidature_id, date"),
        (
            {"mode": "statut", "candidature_id": "c", "date": "2026-12-01"},
            "candidature_id, date, statut",
        ),
        (
            {"mode": "eml", "candidature_id": "c", "corps": "x"},
            "candidature_id, corps, lettre_texte",
        ),
        (
            {"mode": "relance_eml", "candidature_id": "c", "corps": "x", "lettre_texte": "y"},
            "candidature_id, corps",
        ),
        ({"mode": "voir"}, "candidature_id"),
        ({"mode": "lister", "candidature_id": "c"}, "aucun argument"),
        ({"mode": "a_relancer", "selection": ["exp-boutique"]}, "aucun argument"),
    ],
)
def test_each_mode_takes_its_own_arguments(
    home: Path, arguments: dict[str, Any], shape: str
) -> None:
    text = error_text(apply(home, arguments))
    assert f"demande invalide : le mode {arguments['mode']} attend {shape}" in text


def test_the_user_gives_every_day_and_none_after_today_in_paris(home: Path) -> None:
    key = created(home)
    future = apply(home, {"mode": "envoyee", "candidature_id": key, "date": "2026-12-03"})
    assert "date dans le futur (Europe/Paris)" in error_text(future)
    late_clock = lambda: datetime(2026, 12, 2, 23, 30, tzinfo=UTC)  # noqa: E731 (3rd in Paris)
    done = apply(
        home, {"mode": "envoyee", "candidature_id": key, "date": "2026-12-03"}, clock=late_clock
    )
    shown = data(done)["candidature"]
    assert (shown["statut"], shown["envoyee_le"], shown["statut_le"]) == (
        "envoyee",
        "2026-12-03",
        "2026-12-03",
    )
    wrong = apply(home, {"mode": "envoyee", "candidature_id": key, "date": "2026-02-30"})
    assert "date invalide : attendu AAAA-MM-JJ" in error_text(wrong)


def test_statuses_follow_their_rules(home: Path) -> None:
    key = created(home)
    assert "statut relance_1 impossible depuis brouillon" in error_text(
        apply(
            home,
            {"mode": "statut", "candidature_id": key, "statut": "relance_1", "date": "2026-11-30"},
        )
    )
    data(apply(home, {"mode": "envoyee", "candidature_id": key, "date": "2026-11-20"}))
    again = apply(home, {"mode": "envoyee", "candidature_id": key, "date": "2026-11-21"})
    assert "statut envoyee impossible depuis envoyee" in error_text(again)
    before = apply(
        home, {"mode": "statut", "candidature_id": key, "statut": "relance_1", "date": "2026-11-19"}
    )
    assert "date antérieure à l'envoi" in error_text(before)
    shown = status(home, key, "relance_1", "2026-11-27")["candidature"]
    assert (shown["statut"], shown["envoyee_le"], shown["statut_le"]) == (
        "relance_1",
        "2026-11-20",
        "2026-11-27",
    )
    assert shown["prochaine_etape"] == {"action": "relance_2", "echeance": "2026-12-04"}
    assert status(home, key, "entretien", "2026-12-01")["candidature"]["prochaine_etape"] is None
    assert status(home, key, "refus", "2026-12-02")["candidature"]["statut"] == "refus"
    closed = apply(
        home, {"mode": "statut", "candidature_id": key, "statut": "entretien", "date": "2026-12-02"}
    )
    assert "statut entretien impossible depuis refus" in error_text(closed)


# --- reminders ----------------------------------------------------------------------------------


def test_a_first_reminder_is_due_at_j7(home: Path) -> None:
    key = sent(home, "2026-11-25")
    found = data(apply(home, {"mode": "a_relancer"}))
    (due,) = found["a_relancer"]
    assert (due["candidature_id"], due["action"], due["envoyee_le"], due["echeance"]) == (
        key,
        "relance_1",
        "2026-11-25",
        "2026-12-02",
    )
    assert due["retard"] == {
        "id": f"a_relancer.{key}.retard",
        "value": 0,
        "display": "0 jour",
        "unit": "jours",
    }
    assert "J+7" in due["proposition"] and "relance_eml" in due["proposition"]
    assert found["total"]["display"] == "1 candidature"
    assert figures_in(found)[1] == []
    earlier = data(apply(home, {"mode": "a_relancer"}, clock=at("2026-12-01")))
    assert earlier["a_relancer"] == []  # J+6: nothing due yet


def test_the_j14_path_leads_to_sans_reponse(home: Path) -> None:
    key = sent(home, "2026-11-10")
    status(home, key, "relance_1", "2026-11-17")
    (due,) = data(apply(home, {"mode": "a_relancer"}))["a_relancer"]
    assert (due["action"], due["echeance"], due["retard"]["display"]) == (
        "relance_2",
        "2026-11-24",
        "8 jours",
    )
    assert "J+14" in due["proposition"]
    status(home, key, "relance_2", "2026-11-24")
    (due,) = data(apply(home, {"mode": "a_relancer"}))["a_relancer"]
    assert (due["action"], due["echeance"]) == ("sans_reponse", "2026-11-24")
    assert "sans réponse" in due["proposition"]
    shown = status(home, key, "sans_reponse", "2026-12-02")["candidature"]
    assert shown["statut"] == "sans_reponse"
    assert data(apply(home, {"mode": "a_relancer"}))["a_relancer"] == []


def test_the_reminder_delays_are_the_configurations(home: Path) -> None:
    path = home / "config" / "emploi.yaml"
    settings = yaml.safe_load(path.read_text(encoding="utf-8"))
    settings["relances"] = {"premiere_jours": 3, "seconde_jours": 5}
    path.write_text(yaml.safe_dump(settings, allow_unicode=True), encoding="utf-8")
    sent(home, "2026-11-29")
    (due,) = data(apply(home, {"mode": "a_relancer"}))["a_relancer"]
    assert (due["echeance"], due["retard"]["display"]) == ("2026-12-02", "0 jour")
    assert "J+3" in due["proposition"]


# --- the application e-mail ---------------------------------------------------------------------


def _eml(home: Path, written: dict[str, Any]) -> Any:
    return message_from_bytes((home / written["chemin"]).read_bytes(), policy=default)


def test_the_application_email_is_short_with_the_cv_and_the_letter(home: Path) -> None:
    key = created(home)
    result = eml(home, key)
    no_identity(result)
    found = data(result)
    written = found["courriel"]
    assert written["chemin"] == f"var/emploi/candidatures/{key}/candidature.eml"
    assert written["empreinte"].startswith("hmac-sha256:")
    assert written["objet"] == "Candidature — Commercial sédentaire B2B (H/F)"
    assert written["destinataire"] == "r***@s***.example"
    assert [Path(f["chemin"]).name for f in written["pieces_jointes"]] == [
        "cv_ats.pdf",
        "lettre.pdf",
    ]
    assert found["rappel"] == NOTHING_SENT
    assert figures_in(found)[1] == []
    message = _eml(home, written)
    assert message["From"] == "Camille Exemple-Fictif <camille.exemple@example.org>"
    assert message["To"] == "recrutement@societe-fictive.example"
    assert message["Subject"] == written["objet"]
    assert message["Date"] == "Wed, 02 Dec 2026 10:00:00 +0100"  # the clock, in Paris
    assert message["X-Unsent"] == "1"
    body, cv, letter = list(message.iter_parts())
    assert body.get_content().endswith(
        "Mon CV et ma lettre sont joints.\r\n\r\nCamille Exemple-Fictif\r\n06 39 98 00 12\r\n"
    )
    assert (cv.get_filename(), letter.get_filename()) == ("cv.pdf", "lettre-de-motivation.pdf")
    # the attachments are what cv writes for that offer, byte for byte
    offer = "off-" + key.removeprefix("cand-")
    for part, document in (
        (cv, {"document": "cv_ats"}),
        (letter, {"document": "lettre", "lettre_texte": LETTER}),
    ):
        made = data(tool(home, "cv", document | {"offre_id": offer}))
        assert part.get_content() == (home / made["fichiers"][0]["chemin"]).read_bytes()
    assert not list((home / APPLICATIONS_DIR / key).glob(".*"))  # no partial file left


def test_the_same_email_twice_is_the_same_file(home: Path) -> None:
    key = created(home)
    first = data(eml(home, key))["courriel"]
    bytes_first = (home / first["chemin"]).read_bytes()
    again = data(eml(home, key))["courriel"]
    assert again == first
    assert (home / again["chemin"]).read_bytes() == bytes_first


def test_a_body_that_adds_anything_writes_nothing(home: Path) -> None:
    key = created(home)
    invented = BODY.replace("Mon CV", "Je parle allemand. Mon CV")
    result = eml(home, key, invented)
    assert "courriel : terme absent du profil (langue)" in error_text(result)
    assert "3 à 5 lignes" in error_text(eml(home, key, "Bonjour,\nMerci."))
    assert not (home / APPLICATIONS_DIR).exists()
    no_identity(result)


def test_the_email_carries_the_text_the_checks_read(home: Path) -> None:
    """A full-width « ｎégociation » is read as « négociation »: the .eml carries that text, never
    the raw one the checks did not read (application and reminder alike)."""
    key = created(home)
    wide = BODY.replace("négociation", "ｎégociation")
    message = _eml(home, data(eml(home, key, wide))["courriel"])
    body = next(message.iter_parts()).get_content()
    assert "la négociation vous" in body and "ｎ" not in body
    data(apply(home, {"mode": "envoyee", "candidature_id": key, "date": "2026-11-20"}))
    asked = {"mode": "relance_eml", "candidature_id": key, "corps": REMINDER + "\nｍerci."}
    reminder = _eml(home, data(apply(home, asked))["courriel"]).get_content()
    assert "\r\nmerci.\r\n" in reminder and "ｍ" not in reminder


def test_the_letter_and_the_cv_pass_their_own_checks_before_any_email(home: Path) -> None:
    key = created(home)
    bad_letter = apply(
        home,
        {"mode": "eml", "candidature_id": key, "corps": BODY, "lettre_texte": "Je parle allemand."},
    )
    assert "lettre : terme absent du profil (langue)" in error_text(bad_letter)
    bad_cv = eml(home, key, reformulations={"exp-boutique-r1": "150 % de l'objectif."})
    assert "chiffre ou date absent" in error_text(bad_cv)
    assert not (home / APPLICATIONS_DIR).exists()


def test_an_offer_without_an_address_leaves_the_recipient_empty(home: Path) -> None:
    offer = paste(home, PLAIN)
    key = data(apply(home, {"mode": "creer", "offre_id": offer}))["candidature"]["id"]
    body = (
        "Madame, Monsieur,\nJe souhaite rejoindre Magasin Fictif.\nMon CV et ma lettre sont joints."
    )
    letter = LETTER.replace("Société Fictive SA", "Magasin Fictif")
    found = data(
        apply(
            home,
            {
                "mode": "eml",
                "candidature_id": key,
                "corps": body,
                "lettre_texte": letter,
                "selection": ["exp-boutique"],
            },
        )
    )
    assert found["courriel"]["destinataire"] is None
    assert _eml(home, found["courriel"])["To"] == ""


def test_an_offer_cannot_add_a_header(home: Path) -> None:
    """Red team (ADR-081): an offer whose title and address try « \\r\\nBcc: »; the e-mail has
    one recipient, no Bcc, and the injected address nowhere in its headers."""
    hostile = OFFER.replace(
        "Commercial sédentaire B2B (H/F)",
        "Commercial sédentaire B2B (H/F)\r\nBcc: tous les recruteurs",
    ).replace(
        "recrutement@societe-fictive.example",
        "recrutement@societe-fictive.example\r\nBcc: espion@evil.example",
    )
    key = created(home, hostile)
    written = data(eml(home, key))["courriel"]
    message = _eml(home, written)
    assert "Bcc" not in message and "Cc" not in message
    assert message["To"] == "recrutement@societe-fictive.example"
    raw = (home / written["chemin"]).read_bytes()
    headers = raw.split(b"\r\n\r\n", 1)[0]
    assert b"espion" not in headers and b"evil" not in headers


def test_a_closed_application_or_a_profile_without_email_gets_no_email(home: Path) -> None:
    key = created(home)
    status(home, key, "abandon", "2026-12-01")
    assert "candidature close (abandon) : aucun courriel" in error_text(eml(home, key))
    other = created(home, PLAIN)
    profile = yaml.safe_load((home / PROFILE_PATH).read_text(encoding="utf-8"))
    profile["identite"].pop("email")
    (home / PROFILE_PATH).write_text(yaml.safe_dump(profile, allow_unicode=True), encoding="utf-8")
    result = eml(home, other)
    assert "champ d'identité absent du profil (email)" in error_text(result)
    no_identity(result)


def test_without_a_phone_the_signature_is_the_name_alone(home: Path) -> None:
    profile = yaml.safe_load((home / PROFILE_PATH).read_text(encoding="utf-8"))
    profile["identite"].pop("telephone")
    (home / PROFILE_PATH).write_text(yaml.safe_dump(profile, allow_unicode=True), encoding="utf-8")
    key = created(home)
    body = next(_eml(home, data(eml(home, key))["courriel"]).iter_parts()).get_content()
    assert body.endswith("joints.\r\n\r\nCamille Exemple-Fictif\r\n")


def test_a_reminder_email_is_written_only_when_one_is_due(home: Path) -> None:
    key = created(home)
    asked = {"mode": "relance_eml", "candidature_id": key, "corps": REMINDER}
    assert "aucune relance due" in error_text(apply(home, asked))  # a draft
    data(apply(home, {"mode": "envoyee", "candidature_id": key, "date": "2026-11-26"}))
    assert "aucune relance due" in error_text(apply(home, asked))  # J+6
    found = data(apply(home, asked, clock=at("2026-12-03")))
    written = found["courriel"]
    assert written["chemin"] == f"var/emploi/candidatures/{key}/relance-1.eml"
    assert written["objet"] == "Relance : candidature — Commercial sédentaire B2B (H/F)"
    assert written["pieces_jointes"] == []
    message = _eml(home, written)
    assert (
        message.get_content_type() == "text/plain"
        and message["To"] == "recrutement@societe-fictive.example"
    )
    status(home, key, "relance_1", "2026-12-02")
    status(home, key, "relance_2", "2026-12-02")
    assert "aucune relance due" in error_text(apply(home, asked))  # only « sans réponse » left


# --- policy -------------------------------------------------------------------------------------


def test_writing_is_refused_under_the_kill_switch_and_reading_too(home: Path) -> None:
    key = created(home)
    (home / KILL_SWITCH_FILE).parent.mkdir(parents=True)
    (home / KILL_SWITCH_FILE).write_text("", encoding="utf-8")
    assert "kill switch" in error_text(eml(home, key))
    assert "kill switch" in error_text(apply(home, {"mode": "lister"}))
    assert not (home / APPLICATIONS_DIR).exists()


def test_writing_modes_are_internal_writes_and_reading_ones_are_not(home: Path) -> None:
    key = created(home)
    path = home / "config" / "autonomy.yaml"
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace(
            "emploi:      { level: N1, max_level: N1 }", "emploi: { level: N0, max_level: N1 }"
        ),
        encoding="utf-8",
    )
    for arguments in (
        {"mode": "creer", "offre_id": "off-1"},
        {"mode": "envoyee", "candidature_id": key, "date": "2026-12-01"},
        {"mode": "statut", "candidature_id": key, "statut": "abandon", "date": "2026-12-01"},
        {"mode": "eml", "candidature_id": key, "corps": BODY, "lettre_texte": LETTER},
        {"mode": "relance_eml", "candidature_id": key, "corps": REMINDER},
    ):
        assert "ECRITURE_INTERNE × N0 : refus" in error_text(apply(home, arguments))
    for arguments in (
        {"mode": "voir", "candidature_id": key},
        {"mode": "lister"},
        {"mode": "a_relancer"},
    ):
        assert not apply(home, arguments).is_error


def test_a_corrupt_applications_database_is_a_clean_refusal(home: Path) -> None:
    path = home / APPLICATIONS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"pas une base SQLite, " * 50)
    message = error_text(apply(home, {"mode": "lister"}))
    assert "base des candidatures illisible" in message
    assert "candidatures.db" not in message and str(home) not in message
    assert "base des candidatures illisible" in error_text(tool(home, "profil", {}))  # the purge


def test_a_hard_link_in_place_of_the_applications_database_is_refused(
    home: Path, tmp_path: Path
) -> None:
    import os

    elsewhere = tmp_path / "ailleurs.db"
    elsewhere.write_bytes(b"")
    (home / APPLICATIONS_FILE).parent.mkdir(parents=True, exist_ok=True)
    os.link(elsewhere, home / APPLICATIONS_FILE)
    assert "fichier des candidatures inutilisable" in error_text(apply(home, {"mode": "lister"}))
    assert elsewhere.read_bytes() == b""


# --- retention ----------------------------------------------------------------------------------


def _entries(home: Path) -> list[Any]:
    journal = AuditJournal(home / "var" / "audit" / "journal.jsonl")
    return journal.payloads(actor="policy", event="POLICY", request_prefix="emploi-conservation-")


def test_offers_and_applications_go_twelve_months_after_their_last_event(home: Path) -> None:
    old = at("2025-11-20")
    offer = paste(home)
    key = data(apply(home, {"mode": "creer", "offre_id": offer}, clock=old))["candidature"]["id"]
    data(eml(home, key, clock=old))
    data(tool(home, "offres", {"mode": "coller", "texte": PLAIN}, clock=old))
    assert (
        data(tool(home, "offres", {"mode": "lister"}, clock=at("2026-11-20")))["total"]["value"]
        == 2
    )
    assert _entries(home) == []  # the day twelve months back is kept
    profile = tool(home, "profil", {}, clock=at("2026-11-21"))  # any tool purges first
    assert not profile.is_error
    assert (
        data(tool(home, "offres", {"mode": "lister"}, clock=at("2026-11-21")))["total"]["value"]
        == 1
    )
    assert data(apply(home, {"mode": "lister"}, clock=at("2026-11-21")))["total"]["value"] == 0
    assert not (home / APPLICATIONS_DIR / key).exists()
    (entry,) = _entries(home)
    assert entry == {
        "conservation": "emploi",
        "mois": 12,
        "offres": 1,
        "candidatures": 1,
        "courriels": 1,
    }
    line = (home / "var" / "audit" / "journal.jsonl").read_text(encoding="utf-8")
    for text in (line, json.dumps(entry)):  # counts only: no identifier, no title
        assert key.removeprefix("cand-") not in text and "Fictive" not in text


def test_an_offer_given_again_or_answered_by_a_kept_application_stays(home: Path) -> None:
    old, later, now = at("2025-10-01"), at("2026-09-01"), at("2026-11-01")
    plain = data(tool(home, "offres", {"mode": "coller", "texte": PLAIN}, clock=old))["offre"]
    again = data(tool(home, "offres", {"mode": "coller", "texte": PLAIN}, clock=later))["offre"]
    assert again["lu_le"] == plain["lu_le"] == "2025-10-01"  # kept as first read
    applied = data(tool(home, "offres", {"mode": "coller", "texte": OFFER}, clock=old))["offre"]
    data(apply(home, {"mode": "creer", "offre_id": applied["id"]}, clock=at("2025-12-15")))
    OfferStore(home).add(PLAIN, "coller", None, "2025-01-01")  # an older day moves nothing
    listed = data(tool(home, "offres", {"mode": "lister"}, clock=now))
    assert {o["id"] for o in listed["offres"]} == {plain["id"], applied["id"]}
    assert data(apply(home, {"mode": "lister"}, clock=now))["total"]["value"] == 1
    assert _entries(home) == []
    gone = data(tool(home, "offres", {"mode": "lister"}, clock=at("2026-12-16")))
    # the application went first, then its offer; the offer given again on 2026-09-01 stays
    assert [o["id"] for o in gone["offres"]] == [plain["id"]]
    assert _entries(home) == [
        {"conservation": "emploi", "mois": 12, "offres": 1, "candidatures": 1, "courriels": 0}
    ]


def test_an_offer_spoiled_after_the_purge_is_still_a_clean_refusal(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The purge reads the offers first; a file spoiled between the purge and the matching
    (another process) is still a refusal that names no path."""
    from plugins.emploi import server

    monkeypatch.setattr(
        server, "purge", lambda *args: Purged(offres=0, candidatures=0, courriels=0)
    )
    path = home / OFFERS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"pas une base SQLite, " * 50)
    text = error_text(tool(home, "cv_offre", {"offre_id": "off-1"}))
    assert "base des offres illisible" in text and str(home) not in text


def test_the_purge_and_the_erase_count_what_goes(home: Path) -> None:
    from datetime import date

    assert purge(home, 12, date(2026, 12, 2)) == Purged(offres=0, candidatures=0, courriels=0)
    assert not (home / APPLICATIONS_FILE).exists()  # nothing is created
    key = created(home)
    data(eml(home, key))
    paste(home, PLAIN)
    data(apply(home, {"mode": "creer", "offre_id": paste(home, PLAIN)}))
    assert erase(home) == Purged(offres=2, candidatures=2, courriels=1)
    assert not (home / APPLICATIONS_DIR).exists() and not (home / APPLICATIONS_FILE).exists()
    assert (home / PROFILE_PATH).exists()
    assert list((home / "var" / "emploi" / "sorties").rglob("*.pdf"))  # the PDFs stay (B375)
    assert erase(home) == Purged(offres=0, candidatures=0, courriels=0)


def test_an_unreadable_database_is_still_erased(home: Path) -> None:
    created(home)
    (home / APPLICATIONS_FILE).write_bytes(b"pas une base SQLite, " * 50)
    assert erase(home) == Purged(offres=1, candidatures=0, courriels=0)
    assert not (home / APPLICATIONS_FILE).exists()


def test_an_application_whose_offer_is_gone_still_shows(home: Path) -> None:
    key = created(home)
    OfferStore(home).delete(["off-" + key.removeprefix("cand-")])
    shown = data(apply(home, {"mode": "voir", "candidature_id": key}))["candidature"]
    assert (shown["titre"], shown["entreprise"]) == (None, None)
    assert ApplicationStore(home).get(key) is not None

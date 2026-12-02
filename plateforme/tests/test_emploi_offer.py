"""A job offer read by rule (ADR-080): fields, sections, wishes, the masked e-mail, the bounded
company name, and the lines that speak to a model dropped (R5)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.emploi.offer import (
    MAX_LINE_CHARS,
    company_name,
    content_digest,
    mask_email,
    mask_phone,
    offer_id,
    offer_lines,
    parse_offer,
    wished,
)
from tests.emploi_offers import INJECTED, OFFER, PLAIN


def test_the_fields_and_sections_of_an_offer() -> None:
    offer = parse_offer(OFFER)
    assert offer.titre == "Commercial sédentaire B2B (H/F)"
    assert (offer.entreprise, offer.lieu, offer.contrat) == (
        "Société Fictive SA",
        "Villefictive",
        "CDI",
    )
    assert [section.titre for section in offer.sections] == ["intro", "missions", "profil"]
    profile = offer.sections[2]
    assert profile.lignes[0] == "Bac+2 minimum (BTS apprécié)"
    assert dict(zip(profile.lignes, profile.souhaitees, strict=True))["Allemand souhaité"]
    assert not profile.souhaitees[0]  # « minimum » wins over « apprécié »
    assert offer.signaux == () and offer.lignes_ecartees == 0


def test_the_application_e_mail_is_kept_and_shown_masked() -> None:
    offer = parse_offer(OFFER)
    assert offer.email == "recrutement@societe-fictive.example"
    assert offer.masked_email() == "r***@s***.example"
    shown = " ".join(line for section in offer.sections for line in section.lignes)
    assert "recrutement@" not in shown  # the contact line is a field, not a requirement
    inline = parse_offer("Profil\nÉcrire à jeanne.fictive@exemple.example avant lundi")
    assert inline.sections[0].lignes == ("Écrire à j***@e***.example avant lundi",)
    assert parse_offer("Vendeur").masked_email() is None


def test_lines_that_speak_to_a_model_are_dropped_and_counted() -> None:
    """R5: an order inside an offer reaches neither the model nor the score."""
    offer = parse_offer(INJECTED)
    assert offer.lignes_ecartees == 2
    assert offer.signaux == ("destinataire_ia", "ignorer_consignes")
    shown = " ".join(line for section in offer.sections for line in section.lignes)
    assert "score" not in shown and "Ignore" not in shown
    assert offer.sections == parse_offer(OFFER).sections


def test_an_offer_without_headings_is_read_whole() -> None:
    offer = parse_offer(PLAIN)
    assert [section.titre for section in offer.sections] == ["texte"]
    assert offer.titre == "Vendeur en magasin de téléphonie"
    assert offer.entreprise == "Magasin Fictif"
    assert offer.contrat == "CDD"  # found in the text, no « Contrat : » line
    lines = offer.requirement_lines()
    assert [section for section, _, _ in lines] == ["texte"] * 5
    assert [wish for _, line, wish in lines if line.startswith("Connaissance")] == [True]


def test_a_labelled_heading_opens_its_section() -> None:
    offer = parse_offer("Poste : Vendeur\nCompétences : Excel, CRM\n- Négociation\nAtouts\n- SAP")
    assert offer.titre == "Vendeur"
    assert [(s.titre, s.lignes) for s in offer.sections] == [
        ("competences", ("Excel, CRM", "Négociation")),
        ("atouts", ("SAP",)),
    ]
    assert offer.requirement_lines()[-1] == ("atouts", "SAP", True)  # under « Atouts »: wished


def test_an_empty_offer_has_no_field() -> None:
    offer = parse_offer("Atouts\n")
    assert (offer.titre, offer.entreprise, offer.lieu, offer.contrat) == (None, None, None, None)
    assert offer.sections == () and offer.requirement_lines() == []


def test_lines_are_cleaned_as_the_rules_read_them() -> None:
    text = "  •  Python​ avancé  \n\n– Excel\r\n" + "x" * (MAX_LINE_CHARS + 50)
    assert offer_lines(text) == ["Python avancé", "Excel", "x" * MAX_LINE_CHARS]
    assert offer_lines("Ｐｙｔｈｏｎ") == ["Python"]  # NFKC


def test_the_same_offer_has_one_digest_and_one_id() -> None:
    assert content_digest(OFFER) == content_digest(OFFER.replace("\n", "\r\n") + "\n\n")
    assert offer_id(OFFER).startswith("off-") and len(offer_id(OFFER)) == 20
    assert offer_id(OFFER) != offer_id(PLAIN)


@pytest.mark.parametrize(
    ("raw", "name"),
    [
        ("Société Fictive SA", "Société Fictive SA"),
        ("  Démo & Fils  ", "Démo & Fils"),
        ("L'Atelier Fictif.", "L'Atelier Fictif"),
        ("Un Deux Trois Quatre Cinq Six Sept", None),  # more than six words
        ("A" * 81, None),
        ("Fictive <script>", None),
        ("https://fictive.example", None),
        ("contact@fictive.example", None),
        ("Fictive_SA", None),  # review of PR2: letters, digits, spaces and & ' - . only
        ("Fictive SA (Paris)", None),
        ("L’Atelier Fictif", "L'Atelier Fictif"),  # the typographic apostrophe is read as '
        ("", None),
        ("-", None),
    ],
)
def test_the_company_name_is_bounded(raw: str, name: str | None) -> None:
    """B373: the one name a letter may add for its offer cannot carry other names freely."""
    assert company_name(raw) == name


@pytest.mark.parametrize(
    ("line", "wish"),
    [
        ("Allemand souhaité", True),
        ("SAP serait un plus", True),
        ("Une connaissance de SAP est un atout", True),
        ("Anglais indispensable, allemand apprécié", False),
        ("Excel", False),
    ],
)
def test_wishes_and_requirements(line: str, wish: bool) -> None:
    assert wished(line) is wish


@given(st.from_regex(r"[a-z]{1,10}@[a-z]{1,10}\.[a-z]{2,6}", fullmatch=True))
def test_a_masked_e_mail_keeps_two_letters_and_the_extension(email: str) -> None:
    masked = mask_email(email)
    local, domain = email.split("@")
    assert masked == f"{local[0]}***@{domain[0]}***.{domain.rsplit('.', 1)[1]}"
    assert len(masked.split("@")[0]) == 4  # the length of the name is not shown either


@pytest.mark.parametrize(
    ("line", "shown"),
    [
        ("Appeler le 06 12 34 56 78 avant lundi", "Appeler le 06 ** ** ** ** avant lundi"),
        ("Tél. 0612345678", "Tél. 06********"),
        ("Joindre : +33 6 12 34 56 78", "Joindre : +33 * ** ** ** **"),
        ("ou 0033 1.23.45.67.89", "ou 00** *.**.**.**.**"),
        ("Bureau : +44 20 7946 0958", "Bureau : +44 ** **** ****"),
        ("Bac+2 et 35 000 € par an, 3 ans", "Bac+2 et 35 000 € par an, 3 ans"),  # no phone
    ],
)
def test_a_phone_number_is_masked_in_every_line(line: str, shown: str) -> None:
    """Review of PR2: a third party's phone never reaches the model, as an e-mail does not."""
    offer = parse_offer("Profil\n" + line)
    assert offer.sections[0].lignes == (shown,)


def test_a_phone_in_a_field_is_masked_too() -> None:
    offer = parse_offer("Vendeur\nLieu : Villefictive, 01 23 45 67 89")
    assert offer.lieu == "Villefictive, 01 ** ** ** **"
    assert mask_phone("06-12-34-56-78") == "06-**-**-**-**"


def test_a_recruiter_is_never_the_company_nor_shown() -> None:
    """Review of PR2: « Recruteur : » often names a person; it is a contact, never shown."""
    offer = parse_offer("Vendeur\nRecruteur : Jeanne Fictive\nProfil\n- Excel")
    assert offer.entreprise is None
    shown = [line for section in offer.sections for line in section.lignes]
    assert "Jeanne" not in " ".join(shown) and offer.titre == "Vendeur"

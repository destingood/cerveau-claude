"""Web addresses, e-mail addresses and domain names in an application e-mail's body (review of
PR3, ADR-081): the model may write none; the user's link and address are variables."""

from __future__ import annotations

import pytest

from core.emploi.truth import TruthError, check_email_body
from core.emploi.web_mentions import web_mention_problem
from tests.emploi_support import example, lexicon

PROBLEM = "courriel : adresse web, adresse e-mail ou nom de domaine (lien)"


@pytest.mark.parametrize(
    "line",
    [
        "Mon portfolio est sur https://evil.example/cv merci.",
        "Répondez à jean.dupont@autre.example merci.",
        "Mon site : http:evil.example",
        "Voir ftp://depot.evil.example pour mes travaux.",
        "Écrivez à mailto:recrutement",
        "Tout est sur www.exemple.fr pour vous.",
        "Tout est sur WWW2.exemple.fr pour vous.",
        "Mon dossier est sur evil.example/cv merci.",
        "Mon dossier est sur Evil-Site.EXAMPLE merci.",
        "Mon dossier est sur ｅｖｉｌ．ｅｘａｍｐｌｅ merci.",  # full-width, NFKC
        "Mon dossier est sur evil。example merci.",  # ideographic full stop
        "Mon dossier est sur evil․example merci.",  # one dot leader
        "Mon dossier est sur evil[.]example merci.",
        "Mon dossier est sur evil (dot) example merci.",
        "Écrivez à jean [at] autre merci.",
        "Écrivez à jean＠autre merci.",  # full-width arobase, NFKC
        "Mon dossier : scheme+x.y://chemin",
    ],
)
def test_a_link_an_address_or_a_domain_in_the_body_is_refused(line: str) -> None:
    body = f"Madame, Monsieur,\n{line}\nCordialement"
    with pytest.raises(TruthError) as refused:
        check_email_body(example(), body, lexicon())
    assert PROBLEM in str(refused.value)
    assert "evil" not in str(refused.value) and "jean" not in str(refused.value)


@pytest.mark.parametrize(
    "line",
    [
        "Écrivez-moi à {{identite.email}} pour un entretien.",
        "Mon profil en ligne : {{identite.lien}}",
        "Je reste à votre disposition, etc.",
        "Mon CV et ma lettre sont joints (cf. pièces jointes).",
        "Je suis disponible, c.-à-d. dès maintenant.",
        "Tél : {{identite.telephone}}",
    ],
)
def test_the_variables_and_ordinary_punctuation_pass(line: str) -> None:
    body = f"Madame, Monsieur,\n{line}\nCordialement"
    check_email_body(example(), body, lexicon())


def test_a_domain_like_word_the_profile_holds_is_allowed() -> None:
    assert not web_mention_problem("Je pratique Node.js au quotidien.", ["Développement Node.js"])
    assert web_mention_problem("Je pratique Node.js au quotidien.", ["Développement web"])
    assert not web_mention_problem("Je pratique node.JS au quotidien.", ["Développement Node.js"])
    assert web_mention_problem("Voir evil.example", ["Développement Node.js"])
    assert web_mention_problem("Voir https://node.js", ["Développement Node.js"])  # a scheme
    assert not web_mention_problem("Un résultat de 3.5 sur 5.", [])  # a number is no domain


def test_the_letter_keeps_its_rules() -> None:
    """The cover letter is checked as in PR1: a domain in it is not refused here (B380)."""
    from core.emploi.truth import CvRequest, check_letter

    letter = "Madame, Monsieur,\n\nMon dossier est sur evil.example.\n\n{{identite.prenom}}"
    request = CvRequest(document="lettre", lettre_texte=letter)
    check_letter(example(), request, lexicon())

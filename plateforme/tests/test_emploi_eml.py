"""The application e-mail (ADR-081): an RFC 5322 ``.eml`` built by the standard library, the same
bytes for the same content, no header a value can add, and a body under the letter's checks."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from email import message_from_bytes
from email.policy import default

import pytest

from core.emploi.eml import (
    APPLICATION,
    MAX_SUBJECT_CHARS,
    REMINDER,
    Attachment,
    Draft,
    EmlError,
    address,
    build_eml,
    header_value,
    subject,
)
from core.emploi.truth import LETTER_RULES, TruthError, check_email_body
from tests.emploi_support import example, lexicon

KEY = b"k" * 32
PARIS = timezone(timedelta(hours=1))
WHEN = datetime(2026, 12, 2, 10, 0, tzinfo=PARIS)
BODY = (
    "Madame, Monsieur,\n"
    "Je vous adresse ma candidature au poste de commercial sédentaire.\n"
    "Vous trouverez mon CV et ma lettre de motivation en pièces jointes.\n"
    "Je reste à votre disposition pour un entretien."
)


def draft(**change: object) -> Draft:
    fields: dict[str, object] = {
        "sender_name": "Alix Démo-Fictif",
        "sender_address": "alix.demo@example.org",
        "to": "recrutement@societe-fictive.example",
        "subject": subject("Commercial sédentaire B2B (H/F)"),
        "body": BODY + "\n\nAlix Démo-Fictif\n",
        "attachments": (
            Attachment("cv.pdf", b"%PDF-1.7 cv"),
            Attachment("lettre-de-motivation.pdf", b"%PDF-1.7 lettre"),
        ),
        "written_at": WHEN,
    }
    return Draft(**(fields | change))  # type: ignore[arg-type]


def parsed(data: bytes):
    return message_from_bytes(data, policy=default)


def test_the_eml_is_an_rfc_5322_draft_with_its_two_pdfs() -> None:
    data = build_eml(draft(), KEY)
    assert b"\r\n" in data and b"\n" not in data.replace(b"\r\n", b"")  # CRLF only
    assert data.isascii()  # every non-ASCII header is an RFC 2047 word, the body is QP
    message = parsed(data)
    assert message["From"] == "Alix Démo-Fictif <alix.demo@example.org>"
    assert message["To"] == "recrutement@societe-fictive.example"
    assert message["Subject"] == "Candidature — Commercial sédentaire B2B (H/F)"
    assert message["Date"] == "Wed, 02 Dec 2026 10:00:00 +0100"
    assert message["X-Unsent"] == "1"
    assert b"=?utf-8?" in data  # the subject and the name, encoded
    assert message.get_content_type() == "multipart/mixed"
    body, *files = list(message.iter_parts())
    assert body.get_content() == (BODY + "\n\nAlix Démo-Fictif\n").replace("\n", "\r\n")
    assert [(f.get_filename(), f.get_content_type()) for f in files] == [
        ("cv.pdf", "application/pdf"),
        ("lettre-de-motivation.pdf", "application/pdf"),
    ]
    assert [f.get_content() for f in files] == [b"%PDF-1.7 cv", b"%PDF-1.7 lettre"]
    assert sorted(message.keys()) == sorted(
        ["From", "To", "Subject", "Date", "X-Unsent", "MIME-Version", "Content-Type"]
    )


def test_the_same_content_gives_the_same_bytes_and_a_keyed_boundary() -> None:
    first = build_eml(draft(), KEY)
    assert build_eml(draft(), KEY) == first
    boundary = parsed(first).get_boundary()
    assert boundary.startswith("=_cerveau_") and len(boundary) == len("=_cerveau_") + 40
    assert parsed(build_eml(draft(), b"x" * 32)).get_boundary() != boundary  # keyed
    assert parsed(build_eml(draft(body="Autre\ncorps\nici\n"), KEY)).get_boundary() != boundary
    later = build_eml(draft(written_at=WHEN + timedelta(days=1)), KEY)
    assert parsed(later)["Date"] == "Thu, 03 Dec 2026 10:00:00 +0100"


def test_without_an_address_the_recipient_is_left_empty() -> None:
    message = parsed(build_eml(draft(to=None), KEY))
    assert message["To"] == ""
    assert "To" in message


def test_a_reminder_has_no_attachment_and_its_own_subject() -> None:
    reminder = draft(subject=subject("Commercial", reminder=True), attachments=())
    message = parsed(build_eml(reminder, KEY))
    assert message["Subject"] == REMINDER + "Commercial"
    assert message.get_content_type() == "text/plain"
    assert APPLICATION.startswith("Candidature")


ENCODED_BCC = "=?utf-8?q?=0D=0ABcc=3A_espion=40evil.example?="
ENCODED_BIDI = "=?utf-8?q?=E2=80=AE?="


@pytest.mark.parametrize(
    "injected",
    [
        "\r\nBcc: espion@evil.example",
        "\nBcc: x",
        "\r",
        "\x85",
        # review of PR3: the line and paragraph separators, an RFC 2047 word that decodes to a
        # line break or to a bidi control, and a bidi control as it is
        "\u2028Bcc: espion@evil.example",
        "\u2029",
        " " + ENCODED_BCC,
        " " + ENCODED_BIDI,
        "\u202e",
    ],
)
@pytest.mark.parametrize(
    ("field", "header"),
    [
        ("sender_name", "From"),
        ("sender_address", "From"),
        ("to", "To"),
        ("subject", "Subject"),
    ],
)
def test_no_value_can_add_a_header(injected: str, field: str, header: str) -> None:
    """ADR-081: a line break in any header value is refused, named by its header alone."""
    base = str(getattr(draft(), field))
    with pytest.raises(EmlError, match=f"^en-tête {header} refusé") as refused:
        build_eml(draft(**{field: base + injected}), KEY)
    assert "espion" not in str(refused.value) and "evil" not in str(refused.value)


def test_an_attachment_name_cannot_add_a_header_either() -> None:
    bad = (Attachment("cv.pdf\r\nBcc: x@evil.example", b"%PDF"),)
    with pytest.raises(EmlError, match=r"^en-tête Content-Disposition refusé"):
        build_eml(draft(attachments=bad), KEY)


@pytest.mark.parametrize(
    "position", ["Commercial\r\nBcc: espion@evil.example", "Commercial Bcc: x", "a\tb"]
)
def test_a_position_with_a_break_makes_no_subject(position: str) -> None:
    with pytest.raises(EmlError, match="en-tête Subject refusé : retour à la ligne"):
        subject(position)


def test_a_subject_is_one_bounded_line() -> None:
    assert subject("  Vendeur   en  boutique ") == "Candidature — Vendeur en boutique"
    assert len(subject("x" * 500)) == MAX_SUBJECT_CHARS
    with pytest.raises(EmlError, match="poste vide"):
        subject("   ")


@pytest.mark.parametrize(
    "value",
    ["pas une adresse", "a@b", "a b@example.org", "a@example.org>, x@evil.example", "<a@b.fr>"],
)
def test_only_a_plain_address_is_accepted(value: str) -> None:
    with pytest.raises(EmlError, match=r"^en-tête To refusé : adresse e-mail invalide$"):
        address("To", value)
    with pytest.raises(EmlError, match=r"^en-tête From refusé : adresse e-mail invalide$"):
        build_eml(draft(sender_address=value), KEY)


def test_a_clock_without_a_zone_is_refused() -> None:
    with pytest.raises(EmlError, match="en-tête Date refusé"):
        build_eml(draft(written_at=datetime(2026, 12, 2, 10, 0)), KEY)


def test_header_values_without_a_break_pass_as_they_are() -> None:
    assert header_value("Subject", "Société Fictive — poste") == "Société Fictive — poste"
    assert build_eml(draft(written_at=datetime(2026, 12, 2, 9, 0, tzinfo=UTC)), KEY)


@pytest.mark.parametrize(
    "position",
    [
        "Commercial " + ENCODED_BCC + " (H/F)",
        "Vendeur " + ENCODED_BIDI + " conseil",
        "Vendeur =?iso-8859-1?b?DQpCY2M6IHg=?=",
    ],
)
def test_an_encoded_word_in_the_position_makes_no_subject(position: str) -> None:
    """Review of PR3: the email package decodes an RFC 2047 word when the header is set; the
    decoded subject would hold « \\r\\nBcc: » or a bidi control. Refused, the value unnamed."""
    with pytest.raises(EmlError, match=r"^en-tête Subject refusé : .*mot encodé$") as refused:
        subject(position)
    assert "espion" not in str(refused.value) and "=?" not in str(refused.value)


@pytest.mark.parametrize(
    ("field", "value", "header"),
    [
        ("subject", APPLICATION + "Commercial " + ENCODED_BCC, "Subject"),
        ("subject", APPLICATION + "Vendeur " + ENCODED_BIDI, "Subject"),
        ("sender_name", "Alix " + ENCODED_BCC, "From"),
    ],
)
def test_the_decoded_headers_are_checked_again_once_built(
    monkeypatch: pytest.MonkeyPatch, field: str, value: str, header: str
) -> None:
    """Review of PR3: should the first check miss an encoded word, the message read back as a
    mail client decodes it is refused all the same."""
    from core.emploi import eml

    monkeypatch.setattr(eml, "ENCODED_WORD", "\x00\x00")  # the first check, blind to it
    with pytest.raises(EmlError, match=f"^en-tête {header} refusé") as refused:
        build_eml(draft(**{field: value}), KEY)
    assert "espion" not in str(refused.value) and "evil" not in str(refused.value)


# --- the body ----------------------------------------------------------------------------------


def test_a_short_body_drawn_on_the_profile_passes_the_letters_checks() -> None:
    text = (
        "Madame, Monsieur,\n\nConseillère de vente, je souhaite rejoindre Société Fictive SA.\n"
        "Mes techniques de vente et la négociation vous seront utiles.\n"
        "Mon CV et ma lettre sont joints."
    )
    body, report = check_email_body(example(), text, lexicon(), "Société Fictive SA")
    assert body == text
    assert report.regles == LETTER_RULES
    assert report.termes.value == 2


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("Bonjour,\nmerci.", "courriel : 3 à 5 lignes non vides attendues"),
        ("a\nb\nc\nd\ne\nf", "courriel : 3 à 5 lignes non vides attendues"),
        ("Bonjour,\nJe parle allemand.\nMerci.", "courriel : terme absent du profil (langue)"),
        ("Bonjour,\nJ'ai 9 ans d'expérience.\nMerci.", "courriel : chiffre ou date absent"),
        ("Bonjour,\nJe rejoindrais Acme Corp.\nMerci.", "courriel : nom propre ou sigle absent"),
        ("Bonjour,\n{{identite.salaire}}\nMerci.", "courriel : variable inconnue"),
        ("Bonjour,\n{{ x\nMerci.", "courriel : accolades doubles hors d'une variable"),
    ],
)
def test_a_body_that_adds_anything_or_is_too_long_is_refused(text: str, problem: str) -> None:
    with pytest.raises(TruthError) as refused:
        check_email_body(example(), text, lexicon(), "Société Fictive SA")
    assert problem in str(refused.value)


def test_the_company_is_allowed_only_when_its_offer_is_given() -> None:
    text = "Bonjour,\nJe souhaite rejoindre Société Fictive SA.\nCordialement"
    with pytest.raises(TruthError, match="nom propre"):
        check_email_body(example(), text, lexicon())
    check_email_body(example(), text, lexicon(), "Société Fictive SA")


def test_a_placeholder_the_profile_cannot_fill_is_refused_in_the_body() -> None:
    from core.emploi.profile import parse_profile
    from tests.emploi_support import example_data

    data = example_data()
    data["identite"].pop("telephone")
    text = "Bonjour,\nMon numéro : {{identite.telephone}}\nMerci."
    with pytest.raises(TruthError, match=r"courriel : champ d'identité absent du profil"):
        check_email_body(parse_profile(data), text, lexicon())

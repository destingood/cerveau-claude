"""The local PDF renderer (ADR-079): every field in order and with its accents, French spaces,
the embedded font's coverage and ToUnicode map, determinism, ATS layout and metadata."""

from __future__ import annotations

import hashlib
import io
import re

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pypdf import PdfReader

from core.emploi import glyphs
from core.emploi.profile import Identite, parse_profile
from core.emploi.render import (
    FONT_DIR,
    HEADINGS,
    RenderError,
    contact_lines,
    fill,
    missing_glyphs,
    render_cv,
    render_letter,
)
from core.emploi.truth import CvRequest, check_cv
from core.emploi.typography import NBSP, NNBSP, french, month, period
from tests.emploi_support import example, example_data, identity_values, lexicon

FONT_SHA256 = {  # Noto Sans 2.004, Ubuntu fonts-noto-core 20201225-2 (ADR-079)
    "NotoSans-Regular.ttf": "89c3c497f618fdaa0b2d1e98fef93582f28c71debd2c4a8cdf41f190ced2909d",
    "NotoSans-Bold.ttf": "e83493c945848ecd4a9ad0f6d19164541a0d3e23a9c952304a00a46e00272ac5",
}


def _reader(data: bytes) -> PdfReader:
    return PdfReader(io.BytesIO(data))


def _text(data: bytes) -> str:
    """The text of every page, spaces as a reader extracts them, then one line per line."""
    reader = _reader(data)
    return "\n".join(page.extract_text() for page in reader.pages).replace(NBSP, " ")


def _flat(text: str) -> str:
    """Without line breaks nor plain spaces (a narrow column wraps); U+202F is kept."""
    return re.sub(f"[ \n{NBSP}]", "", text)


def _in_order(text: str, parts: list[str]) -> None:
    flat, position = _flat(text), 0
    for part in parts:
        found = flat.find(_flat(part), position)
        assert found >= 0, part
        position = found + len(_flat(part))


def _cv(style: str, request: CvRequest | None = None) -> bytes:
    content, _ = check_cv(example(), request or CvRequest(document="cv_ats"), lexicon())
    return render_cv(content, example().identite, style).data  # type: ignore[arg-type]


# --- typography --------------------------------------------------------------------------------


def test_french_spaces() -> None:
    assert french("Pourquoi ? Voici : « oui » ; et non !") == (
        f"Pourquoi{NNBSP}? Voici{NNBSP}: «{NNBSP}oui{NNBSP}»{NNBSP}; et non{NNBSP}!"
    )
    assert french("quoi?!") == f"quoi{NNBSP}?!"
    assert french("112 % et 30 €") == f"112{NBSP}% et 30{NBSP}€"
    assert french("à 10:30, voir https://a.example/x?y=1 ou a@b.example ?") == (
        f"à 10:30, voir https://a.example/x?y=1 ou a@b.example{NNBSP}?"
    )
    assert month("2021-09") == f"septembre{NBSP}2021"
    assert period("2021-09", None) == f"septembre{NBSP}2021{NBSP}– aujourd'hui"
    assert period("2019-06", "2021-08") == f"juin{NBSP}2019{NBSP}– août{NBSP}2021"


@given(st.text(alphabet="ab ;:!?«»%€0123456789", max_size=40))
def test_french_spaces_are_stable_and_lose_no_sign(text: str) -> None:
    once = french(text)
    assert french(once) == once
    strip = re.compile(f"[ {NBSP}{NNBSP}]")
    assert strip.sub("", once) == strip.sub("", text)


# --- the font ----------------------------------------------------------------------------------


def test_the_font_is_the_reviewed_one_with_its_licence() -> None:
    for name, digest in FONT_SHA256.items():
        assert hashlib.sha256((FONT_DIR / name).read_bytes()).hexdigest() == digest
    licence = (FONT_DIR / "OFL.txt").read_text(encoding="utf-8")
    assert "SIL OPEN FONT LICENSE" in licence and "Version 1.1" in licence
    assert "Copyright 2015 Google LLC" in licence


def test_the_font_covers_french_and_says_what_it_lacks() -> None:
    assert missing_glyphs([f"Élève œuvre «{NNBSP}ça{NNBSP}»{NBSP}– 12{NBSP}€ ’ ç"]) == []
    assert missing_glyphs(["a\n\tb", "🙂 ok"]) == ["U+1F642"]


def test_a_font_without_a_narrow_space_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    class Face:
        def __init__(self) -> None:
            self.charToGlyph: dict[int, int] = {}

    class Font:
        def __init__(self, *_args: object) -> None:
            self.face = Face()

    monkeypatch.setattr(glyphs, "TTFont", Font)
    glyphs.fonts.cache_clear()
    try:
        with pytest.raises(RenderError, match=r"U\+202F"):
            glyphs.fonts()
    finally:
        monkeypatch.undo()
        glyphs.fonts.cache_clear()
        glyphs.fonts()


# --- the CV ------------------------------------------------------------------------------------


@pytest.mark.parametrize("style", ["ats", "design"])
def test_every_field_is_in_the_pdf_in_order_with_its_accents(style: str) -> None:
    text = _text(_cv(style))
    profil = example()
    contact = [french(line) for line in contact_lines(profil.identite)]
    main = [
        HEADINGS["profil"],
        HEADINGS["experiences"],
        "Conseillère de vente — Boutique Exemple SARL",
        "septembre 2021 – aujourd'hui",
        french(profil.experiences[0].resultats[0].texte),
        "Vendeuse polyvalente — Maison Démo",
        "juin 2019 – août 2021",
        HEADINGS["formations"],
        "BTS Négociation et digitalisation de la relation client",
        "Lycée Fictif de Villefictive · Bac+2 · 2019",
    ]
    side = [
        HEADINGS["competences"],
        "Techniques de vente (expert)",
        "Négociation (avancé)",
        HEADINGS["langues"],
        "Français (langue maternelle)",
        "Anglais (B2)",
        HEADINGS["permis"],
        "Permis B",
    ]
    name = "Camille Exemple-Fictif"
    if style == "ats":  # one column: name, contact, then the sections, as a parser reads them
        _in_order(text, [name, profil.titre, HEADINGS["contact"], *contact, *main, *side])
        _in_order(text, [HEADINGS["permis"], HEADINGS["interets"], "Course à pied en club"])
    else:  # the side column first, then the main one
        _in_order(text, [HEADINGS["contact"], *contact, *side, name, profil.titre, *main])
    assert f"Téléphone{NNBSP}: " in text  # the narrow space survives, as U+202F (ToUnicode)
    assert "\x7f" not in text and "•" in text  # the bullet is the font's own


def test_the_ats_version_is_one_column_of_paragraphs_without_image() -> None:
    reader = _reader(_cv("ats"))
    meta = reader.metadata
    assert meta is not None
    assert meta.title == "CV — Camille Exemple-Fictif"
    assert meta.author == "Camille Exemple-Fictif"
    assert meta.subject == example().titre
    assert reader.trailer["/Root"]["/Lang"] == "fr-FR"
    page = reader.pages[0]
    assert not page["/Resources"].get("/XObject")  # no image, no text drawn as one
    starts, fonts = _drawn(page)
    assert fonts == {"/AAAAAA+NotoSans-Regular", "/AAAAAA+NotoSans-Bold"}  # embedded subsets
    for font in page["/Resources"]["/Font"].values():
        if "NotoSans" in str(font["/BaseFont"]):
            assert "/ToUnicode" in font
    assert len({round(x) for x in starts}) == 1  # one column: every line starts at the margin


def _drawn(page: object) -> tuple[list[float], set[str]]:
    """Where each visible piece of text starts, and the fonts that draw them."""
    starts: list[float] = []
    fonts: set[str] = set()

    def visit(text: str, cm: list[float], _tm: object, font: object, _size: object) -> None:
        if text.strip():
            starts.append(cm[4])
            fonts.add(str(font["/BaseFont"]))  # type: ignore[index]

    page.extract_text(visitor_text=visit)  # type: ignore[attr-defined]
    return starts, fonts


def test_the_design_version_has_two_columns_and_an_accent() -> None:
    page = _reader(_cv("design")).pages[0]
    lefts = sorted({round(x) for x in _drawn(page)[0]})
    assert len(lefts) == 2 and lefts[0] < 60 < lefts[-1]  # the side column and the main one
    content = page.get_contents().get_data().decode("latin-1")  # type: ignore[union-attr]
    assert ".121569 .360784 .6 rg" in content  # the accent colour, #1F5C99
    assert ".917647 .945098 .972549 rg" in content  # the tint of the side column


@pytest.mark.parametrize("style", ["ats", "design"])
def test_a_pdf_is_deterministic(style: str) -> None:
    assert _cv(style) == _cv(style)


def test_a_long_profile_flows_onto_more_pages() -> None:
    data = example_data()
    results = [{"id": f"r-{n}", "texte": f"Résultat numéro {n} sur la page."} for n in range(12)]
    data["experiences"] = [
        {**data["experiences"][0], "id": f"exp-{n}", "resultats": [
            {**r, "id": f"{r['id']}-{n}"} for r in results
        ]}
        for n in range(6)
    ]  # fmt: skip
    profil = parse_profile(data)
    content, _ = check_cv(profil, CvRequest(document="cv_design"), lexicon())
    for style in ("ats", "design"):
        rendered = render_cv(content, profil.identite, style)  # type: ignore[arg-type]
        assert rendered.pages >= 2
        assert len(_reader(rendered.data).pages) == rendered.pages


def test_a_minimal_profile_renders() -> None:
    profil = parse_profile({"identite": {"prenom": "A", "nom": "B"}, "titre": "Titre"})
    content, _ = check_cv(profil, CvRequest(document="cv_ats"), lexicon())
    for style in ("ats", "design"):
        rendered = render_cv(content, profil.identite, style)  # type: ignore[arg-type]
        assert rendered.pages == 1
    assert contact_lines(profil.identite) == []


def test_a_character_the_font_lacks_renders_nothing() -> None:
    data = example_data()
    data["titre"] = "Vendeuse 🙂"
    profil = parse_profile(data)
    content, _ = check_cv(profil, CvRequest(document="cv_ats"), lexicon())
    with pytest.raises(RenderError, match=r"U\+1F642"):
        render_cv(content, profil.identite, "ats")


# --- the letter --------------------------------------------------------------------------------


def test_the_letter_fills_the_identity_on_the_machine() -> None:
    body = "Madame, Monsieur,\n\nJe postule ; motivée !\n\n{{identite.prenom}} {{ identite.nom }}"
    rendered = render_letter(body, example().identite, example().titre)
    text = _text(rendered.data)
    _in_order(
        text, ["Camille Exemple-Fictif", "Madame, Monsieur,", french("Je postule ; motivée !")]
    )
    assert text.rstrip().endswith("Camille Exemple-Fictif")
    for value in identity_values():
        assert value.replace(NBSP, " ") in text or value == "Hameau-Fictif"
    meta = _reader(rendered.data).metadata
    assert meta is not None and meta.title == "Lettre de motivation — Camille Exemple-Fictif"


def test_a_placeholder_without_a_value_is_an_error() -> None:
    identity = Identite(prenom="A", nom="B")
    assert fill("{{identite.prenom}}", identity) == "A"
    with pytest.raises(RenderError, match=r"identite\.telephone"):
        fill("{{identite.telephone}}", identity)
    with pytest.raises(RenderError, match=r"identite\.salaire"):
        fill("{{identite.salaire}}", identity)


def test_the_word_splitter_keeps_french_spaces_only() -> None:
    assert glyphs._split(f"a b{NNBSP}:{NBSP}c\td".encode()) == ["a", f"b{NNBSP}:{NBSP}c", "d"]
    assert glyphs._split("a,b", ",") == ["a", "b"]
    assert glyphs._split("a,b", b",") == ["a", "b"]


def test_a_licence_without_mobility_and_a_mobility_without_licence() -> None:
    for change in ({"mobilite": None}, {"permis": []}):
        data = {**example_data(), **change}
        profil = parse_profile(data)
        content, _ = check_cv(profil, CvRequest(document="cv_ats"), lexicon())
        text = _text(render_cv(content, profil.identite, "ats").data)
        assert ("Permis B" in text) is bool(profil.permis)
        assert ("Mobilité" in text) is bool(profil.mobilite)


def test_a_letter_with_a_character_the_font_lacks() -> None:
    with pytest.raises(RenderError, match=r"U\+1F642"):
        render_letter("Bonjour 🙂", example().identite, "t")

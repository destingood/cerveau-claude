"""The local PDF renderer of the CV and the cover letter (ADR-079): ReportLab and Noto Sans.

The only place where the identity block is written: the model handed over placeholders
(``{{identite.nom}}``), and this module fills them in from the profile, on the user's machine.
Nothing leaves the machine.

- **ATS version** (``cv_ats``): one column of paragraphs, no table, no text in an image, the
  contact details in the body, standard French headings, title and language in the PDF
  metadata, so that an applicant tracking system reads it in order.
- **Designed version** (``cv_design``): two frames on the first page (a tinted column for the
  contact details, the skills and the languages; the main column for the rest) and an accent
  colour; later pages have one frame.
- **Letter** (``lettre``): the sender's block, then the paragraphs of the letter.

A PDF is deterministic (``invariant``): the same request on the same profile gives the same bytes.
It is rendered in memory; the plugin writes it (no file is opened here, so no link is followed).
The font is embedded as a subset with its ToUnicode map, so that the text extracts as written,
accents and narrow no-break spaces included. A character the font lacks is refused before
anything is rendered: an identity field by its name only, never its characters
(``core/emploi/glyphs.py``), any other text by its code points.
"""

from __future__ import annotations

import io
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Literal
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    FrameBreak,
    NextPageTemplate,
    PageTemplate,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)

from core.emploi.glyphs import (
    FONT_DIR,
    RenderError,
    fonts,
    identity_glyph_problems,
    missing_glyphs,
)
from core.emploi.profile import IDENTITY_FIELDS, PLACEHOLDER, Identite
from core.emploi.truth import CvContent
from core.emploi.typography import french, period

LANGUAGE = "fr-FR"
CREATOR = "CERVEAU — pack emploi"
ACCENT = HexColor("#1F5C99")
TINT = HexColor("#EAF1F8")
INK = HexColor("#1A1A1A")
MARGIN = 18 * mm
SIDE_X = 12 * mm  # the designed version's side column
SIDE_WIDTH = 56 * mm
GUTTER = 8 * mm
MAIN_X = SIDE_X + SIDE_WIDTH + GUTTER
HEADINGS = {
    "profil": "Profil",
    "experiences": "Expérience professionnelle",
    "formations": "Formation",
    "competences": "Compétences",
    "langues": "Langues",
    "permis": "Permis et mobilité",
    "interets": "Centres d'intérêt",
    "contact": "Coordonnées",
}
CONTACT_LABELS = {
    "telephone": "Téléphone",
    "email": "E-mail",
    "adresse": "Adresse",
    "lien": "Lien",
    "date_naissance": "Date de naissance",
}
SKILL_LEVELS = {
    "notions": "notions",
    "intermediaire": "intermédiaire",
    "avance": "avancé",
    "expert": "expert",
}
Style = Literal["ats", "design"]


@dataclass(frozen=True)
class Rendered:
    """A rendered PDF, in memory: the caller writes it (plugins/emploi/server.py)."""

    data: bytes
    pages: int


def identity_values(identite: Identite) -> dict[str, str | None]:
    return {name: identite.value(name) for name in IDENTITY_FIELDS}


def check_identity(identite: Identite) -> None:
    """Refuse an identity the font cannot print, naming its fields only, never a character."""
    problems = identity_glyph_problems(identity_values(identite))
    if problems:
        raise RenderError(" ; ".join(problems))


def fill(text: str, identite: Identite) -> str:
    """The placeholders of ``text`` replaced by the identity; an unknown one is an error."""

    def value(match: object) -> str:
        name = match.group(1).removeprefix("identite.")  # type: ignore[attr-defined]
        found = identite.value(name) if name in type(identite).model_fields else None
        if found is None:
            raise RenderError(f"variable sans valeur dans le profil : identite.{name}")
        return found

    return PLACEHOLDER.sub(value, text)


def _styles() -> dict[str, ParagraphStyle]:
    regular, bold = fonts()
    base = ParagraphStyle(
        "base",
        fontName=regular,
        fontSize=10,
        leading=13.5,
        textColor=INK,
        alignment=TA_LEFT,
        bulletFontName=regular,
    )
    return {
        "base": base,
        "name": ParagraphStyle("name", parent=base, fontName=bold, fontSize=20, leading=24),
        "title": ParagraphStyle("title", parent=base, fontSize=12, leading=16, spaceAfter=4),
        "heading": ParagraphStyle(
            "heading",
            parent=base,
            fontName=bold,
            fontSize=12,
            leading=16,
            spaceBefore=10,
            spaceAfter=3,
            textColor=ACCENT,
        ),
        "item": ParagraphStyle("item", parent=base, fontName=bold, spaceBefore=5),
        "meta": ParagraphStyle("meta", parent=base, fontSize=9, leading=12),
        "bullet": ParagraphStyle("bullet", parent=base, leftIndent=10, bulletIndent=0),
        "side": ParagraphStyle("side", parent=base, fontSize=9, leading=12),
        "side_heading": ParagraphStyle(
            "side_heading",
            parent=base,
            fontName=bold,
            fontSize=11,
            leading=15,
            spaceBefore=8,
            spaceAfter=2,
            textColor=ACCENT,
        ),
    }


def _p(text: str, style: ParagraphStyle, bullet: str | None = None) -> Paragraph:
    return Paragraph(escape(french(text)), style, bulletText=bullet)


def contact_lines(identite: Identite) -> list[str]:
    lines = []
    address = ", ".join(
        part for part in (identite.adresse, identite.code_postal, identite.ville) if part
    )
    for name, label in CONTACT_LABELS.items():
        value = address or None if name == "adresse" else identite.value(name)
        if value:
            lines.append(f"{label} : {value}")
    return lines


def _skill(item: object) -> str:
    level = getattr(item, "niveau", None)
    label = getattr(item, "libelle", "")
    return f"{label} ({SKILL_LEVELS[level]})" if level else label


def _language(item: object) -> str:
    level = getattr(item, "cecrl", None)
    words = "langue maternelle" if level == "maternelle" else level
    return f"{getattr(item, 'langue', '')} ({words})" if words else getattr(item, "langue", "")


def _formation(item: object) -> tuple[str, str]:
    head = getattr(item, "diplome", "")
    parts = [getattr(item, "ecole", ""), getattr(item, "niveau", None)]
    year = getattr(item, "annee", None)
    parts.append(str(year) if year is not None else None)
    meta = " · ".join(part for part in parts if part)
    detail = getattr(item, "detail", None)
    return head, f"{meta}\n{detail}" if detail else meta


def side_sections(
    content: CvContent, styles: dict[str, ParagraphStyle], heading: str, body: str
) -> list[Flowable]:
    """Skills, languages, licence and mobility: the side column, or the end of the ATS page."""
    flow: list[Flowable] = []
    if content.competences:
        flow.append(_p(HEADINGS["competences"], styles[heading]))
        flow += [_p(_skill(item), styles[body], "•") for item in content.competences]
    if content.langues:
        flow.append(_p(HEADINGS["langues"], styles[heading]))
        flow += [_p(_language(item), styles[body], "•") for item in content.langues]
    if content.permis or content.mobilite:
        flow.append(_p(HEADINGS["permis"], styles[heading]))
        if content.permis:
            flow.append(_p("Permis " + ", ".join(content.permis), styles[body]))
        if content.mobilite:
            flow.append(_p(f"Mobilité : {content.mobilite}", styles[body]))
    return flow


def main_sections(content: CvContent, styles: dict[str, ParagraphStyle]) -> list[Flowable]:
    flow: list[Flowable] = []
    if content.accroche:
        flow += [_p(HEADINGS["profil"], styles["heading"]), _p(content.accroche, styles["base"])]
    if content.experiences:
        flow.append(_p(HEADINGS["experiences"], styles["heading"]))
        for experience, results in content.experiences:
            flow.append(_p(f"{experience.poste} — {experience.entreprise}", styles["item"]))
            place = f"{experience.lieu} · " if experience.lieu else ""
            meta = place + period(experience.debut, experience.fin)
            flow.append(_p(meta, styles["meta"]))
            flow += [_p(result, styles["bullet"], "•") for result in results]
    if content.formations:
        flow.append(_p(HEADINGS["formations"], styles["heading"]))
        for item in content.formations:
            head, meta = _formation(item)
            flow += [_p(head, styles["item"]), *(_p(m, styles["meta"]) for m in meta.split("\n"))]
    return flow


def interests(content: CvContent, styles: dict[str, ParagraphStyle]) -> list[Flowable]:
    if not content.centres_interet:
        return []
    heading = _p(HEADINGS["interets"], styles["heading"])
    return [heading, *(_p(item, styles["base"], "•") for item in content.centres_interet)]


def _texts(content: CvContent) -> list[str]:
    """Every text of the CV but the identity, checked apart (``check_identity``)."""
    texts = [content.titre, content.accroche or "", content.mobilite or "", *content.permis]
    texts += [*content.centres_interet, *CONTACT_LABELS.values(), "Permis", "Mobilité"]
    for experience, results in content.experiences:
        texts += [experience.poste, experience.entreprise, experience.lieu or "", *results]
    for item in content.formations:
        texts += list(_formation(item))
    texts += [_skill(item) for item in content.competences]
    texts += [_language(item) for item in content.langues]
    return [french(text) for text in texts] + list(HEADINGS.values())


def _metadata(kind: str, identite: Identite, subject: str) -> dict[str, object]:
    name = f"{identite.prenom} {identite.nom}"
    return {
        "title": f"{kind} — {name}",
        "author": name,
        "subject": subject,
        "creator": CREATOR,
        "lang": LANGUAGE,
        "invariant": 1,
        "pagesize": A4,
    }


def _write(doc: BaseDocTemplate, flow: Sequence[Flowable], buffer: io.BytesIO) -> Rendered:
    doc.build(list(flow))
    return Rendered(data=buffer.getvalue(), pages=doc.page)


def _check_glyphs(texts: Iterable[str]) -> None:
    """Code points of the public texts the font lacks; never called on the identity."""
    missing = missing_glyphs(texts)
    if missing:
        raise RenderError("caractère absent de la police : " + ", ".join(missing[:5]))


def render_cv(content: CvContent, identite: Identite, style: Style) -> Rendered:
    """The CV as PDF bytes, and its page count; nothing is written here."""
    styles = _styles()
    check_identity(identite)
    _check_glyphs(_texts(content))
    buffer = io.BytesIO()
    name = f"{identite.prenom} {identite.nom}"
    meta = _metadata("CV", identite, content.titre)
    if style == "ats":
        doc = SimpleDocTemplate(
            buffer,
            leftMargin=MARGIN,
            rightMargin=MARGIN,
            topMargin=MARGIN,
            bottomMargin=MARGIN,
            **meta,  # type: ignore[arg-type]
        )
        flow: list[Flowable] = [_p(name, styles["name"]), _p(content.titre, styles["title"])]
        flow.append(_p(HEADINGS["contact"], styles["heading"]))
        flow += [_p(line, styles["base"]) for line in contact_lines(identite)]
        flow += main_sections(content, styles)
        flow += side_sections(content, styles, "heading", "base")
        flow += interests(content, styles)
        return _write(doc, flow, buffer)
    return _design(content, identite, name, meta, styles, buffer)


def _design(
    content: CvContent,
    identite: Identite,
    name: str,
    meta: dict[str, object],
    styles: dict[str, ParagraphStyle],
    buffer: io.BytesIO,
) -> Rendered:
    """The designed CV: a tinted side column on the first page, an accent colour throughout."""
    width, height = A4
    side = Frame(
        SIDE_X, MARGIN, SIDE_WIDTH, height - 2 * MARGIN, id="cote", leftPadding=0, rightPadding=0
    )
    main = Frame(
        MAIN_X,
        MARGIN,
        width - MAIN_X - MARGIN,
        height - 2 * MARGIN,
        id="principal",
        leftPadding=0,
        rightPadding=0,
    )
    later = Frame(MARGIN, MARGIN, width - 2 * MARGIN, height - 2 * MARGIN, id="suite")

    def first_page(canvas: Canvas, _doc: BaseDocTemplate) -> None:
        canvas.saveState()
        canvas.setFillColor(TINT)
        canvas.rect(0, 0, MAIN_X - GUTTER / 2, height, stroke=0, fill=1)
        canvas.setFillColor(ACCENT)
        canvas.rect(0, height - 6 * mm, width, 6 * mm, stroke=0, fill=1)
        canvas.restoreState()

    def next_page(canvas: Canvas, _doc: BaseDocTemplate) -> None:
        canvas.saveState()
        canvas.setFillColor(ACCENT)
        canvas.rect(0, height - 3 * mm, width, 3 * mm, stroke=0, fill=1)
        canvas.restoreState()

    doc = BaseDocTemplate(buffer, **meta)  # type: ignore[arg-type]
    doc.addPageTemplates(
        [
            PageTemplate(id="premiere", frames=[side, main], onPage=first_page),
            PageTemplate(id="suite", frames=[later], onPage=next_page),
        ]
    )
    flow: list[Flowable] = [NextPageTemplate("suite")]
    flow.append(_p(HEADINGS["contact"], styles["side_heading"]))
    flow += [_p(line, styles["side"]) for line in contact_lines(identite)]
    flow += side_sections(content, styles, "side_heading", "side")
    flow += [FrameBreak(), _p(name, styles["name"]), _p(content.titre, styles["title"])]
    flow += [*main_sections(content, styles), *interests(content, styles)]
    return _write(doc, flow, buffer)


def render_letter(text: str, identite: Identite, titre: str) -> Rendered:
    """The letter as PDF bytes: the sender's block, then each paragraph of ``text``."""
    styles = _styles()
    check_identity(identite)
    _check_glyphs([french(PLACEHOLDER.sub(" ", text)), *CONTACT_LABELS.values()])
    filled = fill(text, identite)
    paragraphs = [" ".join(block.split()) for block in filled.split("\n\n") if block.strip()]
    sender = [f"{identite.prenom} {identite.nom}", *contact_lines(identite)]
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        leftMargin=25 * mm,
        rightMargin=25 * mm,
        topMargin=MARGIN,
        bottomMargin=MARGIN,
        **_metadata("Lettre de motivation", identite, titre),  # type: ignore[arg-type]
    )
    flow: list[Flowable] = [_p(line, styles["side"]) for line in sender]
    flow.append(Spacer(1, 12 * mm))
    for paragraph in paragraphs:
        flow += [_p(paragraph, styles["base"]), Spacer(1, 4 * mm)]
    return _write(doc, flow, buffer)


__all__ = [
    "FONT_DIR",
    "RenderError",
    "Rendered",
    "check_identity",
    "contact_lines",
    "fill",
    "fonts",
    "missing_glyphs",
    "render_cv",
    "render_letter",
]

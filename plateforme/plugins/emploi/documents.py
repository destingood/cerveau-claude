"""The documents the emploi plugin writes from the profile: a CV or a letter in PDF (``cv``,
ADR-078) and, for an application, the same PDFs joined to its ``.eml`` (``candidatures``,
ADR-081). One path for both tools, so that an e-mail's attachments are exactly what ``cv`` writes
for that offer, under the same truthfulness check.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from core.emploi.lexicon import Lexicon
from core.emploi.profile import OUTPUT_DIR, Profil
from core.emploi.render import render_cv, render_letter
from core.emploi.truth import CheckReport, CvRequest, Document, check_cv, check_letter
from core.verification.figures import Figure, count
from plugins.emploi.storage import keyed, local_key, private_folder, write_private

NOTHING_SENT = (
    "Rien n'a été envoyé : le document est sur ta machine, à relire avant tout usage ; CERVEAU n'a "
    "aucun outil d'envoi (ADR-078)."
)
STYLES = {"cv_ats": "ats", "cv_design": "design"}


class Written(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    chemin: str  # relative to the project
    empreinte: str  # HMAC-SHA256 of the PDF with the local key: no oracle on the identity
    pages: Figure


class CvResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    document: Document
    dossier: str
    fichiers: list[Written]
    controle: CheckReport
    offre_id: str | None
    rappel: str


def output_id(key: bytes, request: CvRequest, profil: Profil) -> str:
    """The same request on the same profile writes to the same folder, keyed by the local key so
    that the folder's name confirms no guess about the profile."""
    canonical = json.dumps(
        {"demande": request.model_dump(mode="json"), "profil": profil.digest()},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return keyed(key, canonical.encode("utf-8")).removeprefix("hmac-sha256:")[:16]


def write(
    home: Path, profil: Profil, request: CvRequest, lexicon: Lexicon, company: str | None = None
) -> CvResult:
    return store_document(home, prepare_document(profil, request, lexicon, company))


@dataclass(frozen=True)
class Prepared:
    """A document checked and rendered in memory, not yet written."""

    request: CvRequest
    profil: Profil
    data: bytes
    pages: int
    report: CheckReport


def prepare_document(
    profil: Profil, request: CvRequest, lexicon: Lexicon, company: str | None = None
) -> Prepared:
    """The checked document, rendered in memory: nothing is written yet (an e-mail is built
    from it first, and refused before any file when it cannot be, review of PR3)."""
    if request.document == "lettre":
        letter, report = check_letter(profil, request, lexicon, company)
        rendered = render_letter(letter, profil.identite, profil.titre)
    else:
        content, report = check_cv(profil, request, lexicon)
        rendered = render_cv(content, profil.identite, STYLES[request.document])
    return Prepared(request, profil, rendered.data, rendered.pages, report)


def store_document(home: Path, prepared: Prepared) -> CvResult:
    """``prepared`` written under ``var/emploi/sorties/``."""
    request = prepared.request
    key = local_key(home)
    folder = private_folder(home, home / OUTPUT_DIR / output_id(key, request, prepared.profil))
    target = folder / f"{request.document}.pdf"
    write_private(home, target, prepared.data)
    written = Written(
        chemin=target.relative_to(home).as_posix(),
        empreinte=keyed(key, prepared.data),
        pages=count(f"{request.document}.pages", prepared.pages, "pages"),
    )
    return CvResult(
        document=request.document,
        dossier=folder.relative_to(home).as_posix(),
        fichiers=[written],
        controle=prepared.report,
        offre_id=request.offre_id,
        rappel=NOTHING_SENT,
    )


__all__ = [
    "NOTHING_SENT",
    "STYLES",
    "CvResult",
    "Prepared",
    "Written",
    "output_id",
    "prepare_document",
    "store_document",
    "write",
]

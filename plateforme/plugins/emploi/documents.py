"""The documents the emploi plugin writes from the profile: a CV or a letter in PDF (``cv``,
ADR-078) and, for an application, the same PDFs joined to its ``.eml`` (``candidatures``,
ADR-081). One path for both tools, so that an e-mail's attachments are exactly what ``cv`` writes
for that offer, under the same truthfulness check.
"""

from __future__ import annotations

import json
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
    return write_document(home, profil, request, lexicon, company)[0]


def write_document(
    home: Path, profil: Profil, request: CvRequest, lexicon: Lexicon, company: str | None = None
) -> tuple[CvResult, bytes]:
    """The checked document, written under ``var/emploi/sorties/``, and its bytes."""
    if request.document == "lettre":
        letter, report = check_letter(profil, request, lexicon, company)
        rendered = render_letter(letter, profil.identite, profil.titre)
    else:
        content, report = check_cv(profil, request, lexicon)
        rendered = render_cv(content, profil.identite, STYLES[request.document])
    key = local_key(home)
    folder = private_folder(home, home / OUTPUT_DIR / output_id(key, request, profil))
    target = folder / f"{request.document}.pdf"
    write_private(home, target, rendered.data)
    written = Written(
        chemin=target.relative_to(home).as_posix(),
        empreinte=keyed(key, rendered.data),
        pages=count(f"{request.document}.pages", rendered.pages, "pages"),
    )
    result = CvResult(
        document=request.document,
        dossier=folder.relative_to(home).as_posix(),
        fichiers=[written],
        controle=report,
        offre_id=request.offre_id,
        rappel=NOTHING_SENT,
    )
    return result, rendered.data


__all__ = ["NOTHING_SENT", "STYLES", "CvResult", "Written", "output_id", "write", "write_document"]

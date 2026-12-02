"""The ``candidatures`` tool of the emploi plugin (ADR-081): applications followed by rule, the
application e-mail and its reminders written as ``.eml`` files, nothing ever sent.

- ``creer`` (an offer kept by ``offres`` → a ``brouillon``), ``envoyee`` (the day the user sent
  it), ``statut`` (a reminder done, an interview, a refusal, an offer, no answer, given up; on a
  day the user gives), ``eml`` and ``relance_eml`` write; ``voir``, ``lister`` and ``a_relancer``
  only read. No day is invented (R1, R12): the user gives each, and none after today in
  Europe/Paris.
- ``a_relancer`` lists what is due by rule: the first reminder ``premiere_jours`` days after the
  sending day, the second ``seconde_jours`` days after it (« J+7 puis J+14 »), then « sans
  réponse »; each with its due day and how many days late, counted from the injected clock. A
  reminder is a proposal: the status changes only when the user records it.
- ``eml``: « Court + CV + lettre ». The ATS CV and the letter for that offer are written by the
  same code as ``cv`` (``plugins/emploi/documents.py``), under the same check; the body, 3 to 5
  lines, passes the letter's check with the offer's company allowed as one phrase; the subject
  is « Candidature — <poste> »; ``To`` is the offer's application address or empty. The sender
  and the signature are the identity, filled in here from the profile, never seen by a model:
  the output shows the recipient masked and names no identity value. The file is written under
  ``var/emploi/candidatures/<id>/`` (0600, no link followed); the user opens it and sends it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, ConfigDict

from core.config.loader import Config
from core.emploi.applications import (
    Action,
    ApplicationError,
    Recorded,
    Status,
    Step,
    check_after_sending,
    check_after_status,
    check_change,
    check_sending_day,
    next_step,
    user_date,
)
from core.emploi.eml import Attachment, Draft, EmlError, address, build_eml, subject
from core.emploi.lexicon import Lexicon
from core.emploi.offer import mask_email, parse_offer
from core.emploi.profile import Profil
from core.emploi.render import RenderError, fill
from core.emploi.truth import CheckReport, CvRequest, TruthError, check_email_body
from core.verification.figures import Figure, count
from plugins.emploi.applications import (
    APPLICATIONS_DIR,
    MAX_LISTED,
    ApplicationStore,
    StoredApplication,
)
from plugins.emploi.documents import Written, prepare_document, store_document
from plugins.emploi.offer_tools import known_offer
from plugins.emploi.offers import OfferStore
from plugins.emploi.storage import StorageError, keyed, local_key, private_folder, write_private

Mode = Literal["creer", "envoyee", "statut", "eml", "relance_eml", "voir", "lister", "a_relancer"]
WRITING_MODES = frozenset({"creer", "envoyee", "statut", "eml", "relance_eml"})
# The arguments each mode takes: required, then optional.
SHAPES: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "creer": (frozenset({"offre_id"}), frozenset()),
    "envoyee": (frozenset({"candidature_id", "date"}), frozenset()),
    "statut": (frozenset({"candidature_id", "statut", "date"}), frozenset()),
    "eml": (
        frozenset({"candidature_id", "corps", "lettre_texte"}),
        frozenset({"selection", "reformulations"}),
    ),
    "relance_eml": (frozenset({"candidature_id", "corps"}), frozenset()),
    "voir": (frozenset({"candidature_id"}), frozenset()),
    "lister": (frozenset(), frozenset()),
    "a_relancer": (frozenset(), frozenset()),
}
CLOSED: frozenset[Status] = frozenset({"refus", "offre", "abandon"})
ATTACHMENTS = {"cv_ats": "cv.pdf", "lettre": "lettre-de-motivation.pdf"}
NOTHING_SENT = (
    "Rien n'a été envoyé (ADR-078, ADR-081) : une relance est une proposition ; un .eml "
    "s'ouvre dans ta messagerie, se relit et ne part que si tu l'envoies toi-même."
)
PROPOSALS: dict[Action, str] = {
    "relance_1": "Proposer une première relance (J+{first}) ; relance_eml en écrit le brouillon "
    "si l'utilisateur le demande, puis statut relance_1 quand il l'a envoyée.",
    "relance_2": "Proposer une seconde relance (J+{second}) ; relance_eml en écrit le brouillon "
    "si l'utilisateur le demande, puis statut relance_2 quand il l'a envoyée.",
    "sans_reponse": "Deux relances faites : proposer de classer la candidature sans réponse "
    "(statut sans_reponse).",
}
NO_REMINDER = "aucune relance due pour cette candidature : voir a_relancer"
NO_SENDER = (
    "courriel : champ d'identité absent du profil (email), nécessaire à l'expéditeur ; "
    "l'ajouter soi-même dans var/emploi/profil.yaml"
)


class NextStep(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    action: Action
    echeance: str  # AAAA-MM-JJ


class ApplicationView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    offre_id: str
    titre: str | None
    entreprise: str | None
    statut: Status
    cree_le: str
    envoyee_le: str | None
    statut_le: str | None
    prochaine_etape: NextStep | None


class DueReminder(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    candidature_id: str
    titre: str | None
    entreprise: str | None
    action: Action
    envoyee_le: str
    echeance: str
    retard: Figure  # days since the due day, from the injected clock (Europe/Paris)
    proposition: str


class EmailWritten(BaseModel):
    """The ``.eml`` written: where, its keyed digest, what a model may see of it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    chemin: str
    empreinte: str
    objet: str
    destinataire: str | None  # masked (``r***@s***.example``), or none: To left empty
    pieces_jointes: list[Written]
    controle: CheckReport


class ApplicationsResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: Mode
    candidature: ApplicationView | None
    candidatures: tuple[ApplicationView, ...]
    a_relancer: tuple[DueReminder, ...]
    total: Figure
    courriel: EmailWritten | None
    rappel: str = NOTHING_SENT


@dataclass(frozen=True)
class Request:
    """The arguments of a call, absent ones ``None`` (empty lists and maps count as absent)."""

    candidature_id: str | None = None
    offre_id: str | None = None
    date: str | None = None
    statut: Recorded | None = None
    corps: str | None = None
    lettre_texte: str | None = None
    selection: tuple[str, ...] = ()
    reformulations: dict[str, str] | None = None

    def given(self) -> set[str]:
        return {name for name, value in vars(self).items() if value}


@dataclass(frozen=True)
class Context:
    home: Path
    config: Config
    offers: OfferStore
    applications: ApplicationStore
    profile: Callable[[], Profil]
    lexicon: Callable[[], Lexicon]
    now: datetime  # aware: the Date of an e-mail
    today: date  # Europe/Paris


def check_shape(mode: Mode, request: Request) -> None:
    required, optional = SHAPES[mode]
    given = request.given()
    if not required <= given or given - required - optional:
        shape = ", ".join(sorted(required)) or "aucun argument"
        raise ToolError(f"demande invalide : le mode {mode} attend {shape}")


def view(context: Context, found: StoredApplication) -> ApplicationView:
    offer = context.offers.get(found.offre_id)
    parsed = None if offer is None else parse_offer(offer.texte)
    step = _step(context, found)
    return ApplicationView(
        id=found.id,
        offre_id=found.offre_id,
        titre=None if parsed is None else parsed.titre,
        entreprise=None if parsed is None else parsed.entreprise,
        statut=found.statut,
        cree_le=found.cree_le,
        envoyee_le=found.envoyee_le,
        statut_le=found.statut_le,
        prochaine_etape=None
        if step is None
        else NextStep(action=step.action, echeance=step.due.isoformat()),
    )


def _step(context: Context, found: StoredApplication) -> Step | None:
    reminders = context.config.emploi.relances
    sent = None if found.envoyee_le is None else date.fromisoformat(found.envoyee_le)
    return next_step(found.statut, sent, reminders.premiere_jours, reminders.seconde_jours)


def due(context: Context, found: StoredApplication) -> DueReminder | None:
    step = _step(context, found)
    if step is None or step.due > context.today:
        return None
    shown = view(context, found)
    reminders = context.config.emploi.relances
    return DueReminder(
        candidature_id=found.id,
        titre=shown.titre,
        entreprise=shown.entreprise,
        action=step.action,
        envoyee_le=str(found.envoyee_le),
        echeance=step.due.isoformat(),
        retard=count(f"a_relancer.{found.id}.retard", (context.today - step.due).days, "jours"),
        proposition=PROPOSALS[step.action].format(
            first=reminders.premiere_jours, second=reminders.seconde_jours
        ),
    )


def known(context: Context, key: str) -> StoredApplication:
    found = context.applications.get(key)
    if found is None:
        raise ToolError("candidature inconnue : la créer d'abord (mode creer)")
    return found


def applications(context: Context, mode: Mode, request: Request) -> ApplicationsResult:
    check_shape(mode, request)
    try:
        return _run(context, mode, request)
    except (ApplicationError, TruthError, RenderError, EmlError, StorageError) as exc:
        raise ToolError(str(exc)) from None


def _one(context: Context, mode: Mode, found: StoredApplication) -> ApplicationsResult:
    return ApplicationsResult(
        mode=mode,
        candidature=view(context, found),
        candidatures=(),
        a_relancer=(),
        total=count("candidatures.total", 1, "candidatures"),
        courriel=None,
    )


def _run(context: Context, mode: Mode, request: Request) -> ApplicationsResult:
    today = context.today.isoformat()
    if mode == "creer":
        offer = known_offer(context.offers, request.offre_id or "")
        return _one(context, mode, context.applications.create(offer.id, today))
    if mode in ("lister", "a_relancer"):
        every = context.applications.every()
        reminders = [r for r in (due(context, found) for found in every) if r is not None]
        listed = every[:MAX_LISTED] if mode == "lister" else []
        return ApplicationsResult(
            mode=mode,
            candidature=None,
            candidatures=tuple(view(context, found) for found in listed),
            a_relancer=tuple(reminders) if mode == "a_relancer" else (),
            total=count(
                "candidatures.total",
                len(every) if mode == "lister" else len(reminders),
                "candidatures",
            ),
            courriel=None,
        )
    found = known(context, request.candidature_id or "")
    if mode == "voir":
        return _one(context, mode, found)
    if mode in ("envoyee", "statut"):
        day = user_date(request.date or "", context.today)
        wanted: Status = "envoyee" if mode == "envoyee" else request.statut  # type: ignore[assignment]
        check_change(found.statut, wanted)
        sent_on = None if found.envoyee_le is None else date.fromisoformat(found.envoyee_le)
        check_after_sending(day, sent_on)
        status_on = None if found.statut_le is None else date.fromisoformat(found.statut_le)
        check_after_status(day, found.statut, status_on)
        if mode == "envoyee":
            check_sending_day(day, context.today, context.config.emploi.conservation.mois)
        changed = context.applications.change(
            found.id, wanted, day.isoformat(), today, sent=mode == "envoyee"
        )
        return _one(context, mode, changed)
    written = (
        _application_email(context, found, request)
        if mode == "eml"
        else _reminder_email(context, found, request)
    )
    context.applications.touch(found.id, today)
    result = _one(context, mode, known(context, found.id))
    return result.model_copy(update={"courriel": written})


def _sender(profil: Profil) -> tuple[str, str]:
    identite = profil.identite
    if identite.email is None:
        raise ToolError(NO_SENDER)
    return f"{identite.prenom} {identite.nom}", identite.email


def _signed(profil: Profil, body: str) -> str:
    """The body, then the signature, the identity filled in here (never seen by a model)."""
    signature = "{{identite.prenom}} {{identite.nom}}"
    if profil.identite.telephone is not None:
        signature += "\n{{identite.telephone}}"
    return fill(f"{body.rstrip()}\n\n{signature}\n", profil.identite)


def _recipient(email: str | None) -> str | None:
    """The offer's application address, or none when the ``.eml`` cannot carry it (a local part
    over 64 characters, say): ``To`` is then left empty, as for an offer without an address."""
    if email is None:
        return None
    try:
        return address("To", email)
    except EmlError:
        return None


def _application_email(
    context: Context, found: StoredApplication, request: Request
) -> EmailWritten:
    """The e-mail is built, every header checked, before any file is written: a refusal leaves
    neither a PDF nor an ``.eml`` behind (review of PR3)."""
    if found.statut in CLOSED:
        raise ToolError(f"candidature close ({found.statut}) : aucun courriel")
    offer = parse_offer(known_offer(context.offers, found.offre_id).texte)
    profil, words = context.profile(), context.lexicon()
    sender = _sender(profil)
    body, report = check_email_body(profil, request.corps or "", words, offer.entreprise)
    title = subject(offer.titre or "")
    documents = [  # the server's signature already bounds what these models check
        CvRequest(
            document="cv_ats",
            selection=request.selection,
            reformulations=dict(request.reformulations or {}),
            offre_id=found.offre_id,
        ),
        CvRequest(document="lettre", lettre_texte=request.lettre_texte, offre_id=found.offre_id),
    ]
    prepared = [
        prepare_document(profil, document, words, offer.entreprise) for document in documents
    ]
    files = tuple(Attachment(ATTACHMENTS[p.request.document], p.data) for p in prepared)
    mail = Draft(
        sender[0],
        sender[1],
        _recipient(offer.email),
        title,
        _signed(profil, body),
        files,
        context.now,
    )
    key = local_key(context.home)
    data = build_eml(mail, key)
    attached = [w for p in prepared for w in store_document(context.home, p).fichiers]
    return _write_email(context, found, "candidature.eml", mail, (key, data), attached, report)


def _reminder_email(context: Context, found: StoredApplication, request: Request) -> EmailWritten:
    step = _step(context, found)
    if step is None or step.action == "sans_reponse" or step.due > context.today:
        raise ToolError(NO_REMINDER)
    offer = parse_offer(known_offer(context.offers, found.offre_id).texte)
    profil, words = context.profile(), context.lexicon()
    sender = _sender(profil)
    body, report = check_email_body(profil, request.corps or "", words, offer.entreprise)
    name = f"relance-{step.action.removeprefix('relance_')}.eml"
    title = subject(offer.titre or "", reminder=True)
    to = _recipient(offer.email)
    mail = Draft(sender[0], sender[1], to, title, _signed(profil, body), (), context.now)
    key = local_key(context.home)
    return _write_email(context, found, name, mail, (key, build_eml(mail, key)), [], report)


def _write_email(
    context: Context,
    found: StoredApplication,
    name: str,
    mail: Draft,
    built: tuple[bytes, bytes],
    attached: list[Written],
    report: CheckReport,
) -> EmailWritten:
    """The ``.eml`` already built (``built``: the local key and its bytes) under the
    application's folder (0600, no link followed)."""
    key, data = built
    folder = private_folder(context.home, context.home / APPLICATIONS_DIR / found.id)
    target = folder / name
    write_private(context.home, target, data)
    return EmailWritten(
        chemin=target.relative_to(context.home).as_posix(),
        empreinte=keyed(key, data),
        objet=mail.subject,
        destinataire=None if mail.to is None else mask_email(mail.to),
        pieces_jointes=attached,
        controle=report,
    )


__all__ = [
    "NOTHING_SENT",
    "WRITING_MODES",
    "ApplicationsResult",
    "Context",
    "Mode",
    "Request",
    "applications",
]

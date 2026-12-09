"""Markdown and JSON rendering of an answer in format 7.3 (section 7.3, annex D).

Moved out of the LangGraph orchestrator's answer node (decision E9, ADR-082): the Claude Code
evals render the answers they score with it, as the graph did. The answer itself is built
elsewhere; this module only lays it out.
"""

from __future__ import annotations

from core.answering.state import MARKER, Answer, CommitteeView, SourceRef

CONFIDENCE_LABEL = {"faible": "faible", "moyen": "moyen", "eleve": "élevé"}
KIND_SHOWN = {  # Crossref does not say whether an article was peer reviewed (ADR-045)
    "preprint": "préprint, sans relecture par les pairs annoncée",
    "article": "article publié",
}
UNVERIFIED = "Points non vérifiés"
MENTIONS = "Mentions des sources"
NO_DECISION = "Pas de décision"
CHOICE_LABEL = {"agir": "agir", "ne_pas_agir": "ne pas agir", "attendre": "attendre"}


def _source_line(source: SourceRef) -> str:
    details = [f"consulté le {source.retrieved_at}"]
    if source.published:
        details.insert(0, f"publié le {source.published}, date non vérifiée")
    if source.kind in KIND_SHOWN:
        details.insert(0, KIND_SHOWN[source.kind])
    title = source.title or "Sans titre"
    return f"{source.number}. {title} — {source.url} ({' ; '.join(details)})"


def _committee_lines(view: CommitteeView) -> list[str]:
    parts = [f"## Décision du Comité ({view.libelle})", ""]
    choice = CHOICE_LABEL.get(view.decision or "", NO_DECISION.lower())
    parts.append(f"- Décision proposée : {choice}")
    if view.catalyseur:
        parts.append(f"- Catalyseur : {view.catalyseur}")
    if view.horizon:
        parts.append(f"- Horizon : {view.horizon} ({view.horizon_bornes})")
    if view.invalidation:
        parts.append("- Conditions d'invalidation :")
        parts += [f"  - {condition}" for condition in view.invalidation]
    if view.decision is not None:
        parts.append("- Désaccords non résolus :" + ("" if view.desaccords else " aucun"))
        parts += [f"  - {text}" for text in view.desaccords]
    parts.append(f"- Verdict des contrôles : {view.verdict or 'aucun'}")
    parts += [f"  - {reason}" for reason in view.raisons]
    parts += [f"- Séance : {view.record_id}", ""]
    return parts


def render_markdown(answer: Answer) -> str:
    if answer.statut == "refus":
        return f"**Refus.** {answer.message}\n"
    if answer.statut == "clarification":
        numbered = [f"{n}. {q}" for n, q in enumerate(answer.questions, start=1)]
        return "\n".join([answer.message, "", *numbered]) + "\n"
    parts = ["## La Synthèse (Le « Quoi »)", ""]
    if answer.message:
        parts += [f"> {answer.message}", ""]
    parts += [answer.synthese.strip(), ""]
    if answer.comite is not None:
        parts += _committee_lines(answer.comite)
    parts += ["## Le Développement (Le « Pourquoi » et le « Comment »)", ""]
    parts += [answer.developpement.strip() or "Rien à ajouter à la synthèse.", ""]
    if answer.contre_arguments.strip():
        parts += ["### Meilleur argument contraire", "", answer.contre_arguments.strip(), ""]
    parts += ["## Confiance et sources", ""]
    if answer.confiance is not None:
        label = CONFIDENCE_LABEL[answer.confiance.niveau]
        parts += [f"**Confiance : {label}.** {answer.confiance.justification.strip()}", ""]
    parts += ["**Sources**", ""]
    parts += [_source_line(s) for s in answer.sources] or ["Aucune source web."]
    if answer.points_a_verifier:
        parts += ["", f"**Points {MARKER}**", ""]
        parts += [f"- {point}" for point in answer.points_a_verifier]
    if answer.non_verifies:
        parts += ["", f"**{UNVERIFIED}**", ""]
        parts += [f"- {point}" for point in answer.non_verifies]
    if answer.signalements:
        parts += ["", "**Signalements**", ""]
        parts += [f"- {note}" for note in answer.signalements]
    parts += ["", "## Optimisation & Prochaines Étapes", ""]
    steps = [f"{n}. {step}" for n, step in enumerate(answer.prochaines_etapes, start=1)]
    parts += steps or ["Aucune étape proposée."]
    if answer.mentions:  # the notices the sources require, under the answer (G9)
        parts += ["", f"## {MENTIONS}", ""]
        parts += [f"- {text}" for text in answer.mentions]
    return "\n".join(parts).rstrip() + "\n"


def render_json(answer: Answer) -> str:
    return answer.model_dump_json(indent=2) + "\n"

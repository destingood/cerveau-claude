"""`cerveau` command line: feedback, audit, config, registry, finance, portfolio, strategy,
committee, promotion, forecast, learn, memoire, emploi, paper, approvals, evals, api, status,
kill, and the user's own re-arming.

``ask`` and ``eval`` (the promptfoo suites) ran the LangGraph orchestrator; they were set aside
with it (decision E9, ADR-082; branch ``archive/langgraph``)."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from core.answering.packs import PACKS_DIR, PackError, load_packs, pack_problems
from core.audit import AuditError, AuditJournal, default_journal_path, verify
from core.config import FEATURES, BlockedFeatureError, ConfigError, load_config
from core.finance.research.registry import RegistryError
from core.governance.signatures import effective_autonomy, promoted_domains
from core.learning import FeedbackError, default_feedback_path, give_feedback
from core.learning.feedback import NotePseudonymiser
from core.memory import BrainMemory, paris_today
from core.notify import alerts_from
from core.registry import validate_all, validate_plugin
from interfaces.cli.api import api_app
from interfaces.cli.approvals import approvals_app
from interfaces.cli.audit_key import enroll_command
from interfaces.cli.claude_code_evals import claude_code_app
from interfaces.cli.committee import committee_app
from interfaces.cli.common import (
    EXIT_BLOCKED,
    EXIT_ERROR,
    ConfigDirOpt,
    JournalOpt,
    project_root,
)
from interfaces.cli.common import blocked as _blocked
from interfaces.cli.common import fail as _fail
from interfaces.cli.common import load as _load
from interfaces.cli.cyber import cyber_app
from interfaces.cli.emploi import emploi_app
from interfaces.cli.finance import finance_app
from interfaces.cli.forecast import forecast_app
from interfaces.cli.kill_switch import kill_command, rearm_command
from interfaces.cli.learn import learn_app
from interfaces.cli.memory import describe, memory_app
from interfaces.cli.paper import paper_app, status_command
from interfaces.cli.portfolio import portfolio_app
from interfaces.cli.promotion import promotion_app
from interfaces.cli.report import report_app
from interfaces.cli.strategy import registry_errors, strategy_app

if TYPE_CHECKING:
    from core.config.loader import AutonomyConfig, Config

app = typer.Typer(help="CERVEAU : plateforme d'IA personnelle.", no_args_is_help=True)
audit_app = typer.Typer(help="Journal d'audit chaîné (R11).", no_args_is_help=True)
config_app = typer.Typer(help="Configuration et marqueurs bloquants (R7).", no_args_is_help=True)
registry_app = typer.Typer(help="Registre de plugins (R8).", no_args_is_help=True)
app.add_typer(audit_app, name="audit")
audit_app.command("enroll")(enroll_command)  # B362, ADR-077: the bridge's digest key
app.add_typer(config_app, name="config")
app.add_typer(registry_app, name="registry")
app.add_typer(finance_app, name="finance")
app.add_typer(cyber_app, name="cyber")
app.add_typer(emploi_app, name="emploi")
app.add_typer(portfolio_app, name="portfolio")
app.add_typer(strategy_app, name="strategy")
app.add_typer(committee_app, name="committee")
app.add_typer(promotion_app, name="promotion")
app.add_typer(forecast_app, name="forecast")
app.add_typer(learn_app, name="learn")
app.add_typer(memory_app, name="memoire")
app.add_typer(report_app, name="report")
app.add_typer(claude_code_app, name="evals")
app.add_typer(paper_app, name="paper")
app.add_typer(approvals_app, name="approvals")
app.add_typer(api_app, name="api")
app.command("status")(status_command)
app.command("kill")(kill_command)
app.command("rearm")(rearm_command)


@app.callback()
def main() -> None:
    # Redirected output on Windows defaults to cp1252; French messages must stay readable.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")


class Verdict(StrEnum):
    BON = "bon"
    MAUVAIS = "mauvais"


def note_pseudonymiser(config_dir: Path | None) -> Callable[[], NotePseudonymiser]:
    """Presidio, loaded only for a note: a bare verdict works while the PII threshold is unset."""

    def load() -> NotePseudonymiser:
        from core.guardrails.pii import PiiAnalyzer, PiiUnavailableError, Pseudonymiser

        config = _load(config_dir)
        try:
            return Pseudonymiser(PiiAnalyzer.from_config(config))
        except PiiUnavailableError as exc:
            _fail(f"Note bloquée : pseudonymisation indisponible ({exc}).", EXIT_BLOCKED)

    return load


@app.command("feedback")
def feedback(
    request_id: Annotated[
        str, typer.Argument(help="L'identifiant affiché sous la réponse (« — requête … »).")
    ],
    verdict: Annotated[Verdict, typer.Argument(help="bon ou mauvais.")],
    note: Annotated[
        str | None, typer.Argument(help="Note libre, pseudonymisée avant d'être gardée (R6).")
    ] = None,
    journal: JournalOpt = None,
    config_dir: ConfigDirOpt = None,
) -> None:
    """Note une réponse de CERVEAU : bon ou mauvais, avec une note facultative (ADR-011).

    Le verdict va au journal d'audit ; la note, nettoyée, secrets masqués et pseudonymisée, va
    dans var/feedback/, hors du journal, comme donnée non fiable (R5). Codes de sortie : 0 retour
    enregistré, 1 refus (requête inconnue, note trop longue, journal illisible), 2 note bloquée
    tant que la pseudonymisation n'est pas configurée (R7).
    """
    root = project_root()
    audit = AuditJournal(journal or default_journal_path(root))
    try:
        entry = give_feedback(
            audit,
            default_feedback_path(root),
            request_id,
            verdict.value,
            note,
            pseudonymiser=note_pseudonymiser(config_dir),
        )
    except BlockedFeatureError as exc:
        _blocked(exc)
    except (FeedbackError, AuditError) as exc:
        _fail(f"Refus : {exc}", EXIT_ERROR)
    typer.echo(f"Retour « {verdict.value} » enregistré pour la requête {request_id}.")
    counts = audit.read_payload(entry["payload_ref"])["note"]
    if counts is not None:
        masked = sum(counts["pii"].values())
        typer.echo(
            f"Note gardée hors du journal : {masked} donnée(s) personnelle(s) pseudonymisée(s), "
            f"{counts['secrets_masked']} secret(s) masqué(s)."
        )


@audit_app.command("verify")
def audit_verify(
    journal: JournalOpt = None,
    anchor: Annotated[
        str | None,
        typer.Option(help="Ancre externe <seq>:sha256:<hex> pour détecter une troncature."),
    ] = None,
) -> None:
    """Vérifie toute la chaîne de hash du journal."""
    path = journal or default_journal_path(project_root())
    try:
        report = verify(path, anchor=anchor)
    except ValueError as exc:
        typer.echo(f"ERREUR : {exc}", err=True)
        raise typer.Exit(2) from exc
    for warning in report.warnings:
        typer.echo(f"avertissement : {warning}")
    if report.ok:
        typer.echo(f"OK : {report.entries} entrée(s), tête {report.head_seq}:{report.head_hash}")
        if anchor is None and report.entries:
            typer.echo("Sans ancre externe, une troncature de fin de journal reste indétectable.")
        return
    typer.echo(f"ÉCHEC : {len(report.errors)} problème(s) dans {path}", err=True)
    for error in report.errors:
        typer.echo(f"  - {error}", err=True)
    raise typer.Exit(1)


@audit_app.command("head")
def audit_head(journal: JournalOpt = None) -> None:
    """Affiche l'ancre <seq>:<hash> à copier hors de la machine."""
    path = journal or default_journal_path(project_root())
    report = verify(path)
    if not report.ok:
        typer.echo("Journal invalide : lancer `cerveau audit verify`.", err=True)
        raise typer.Exit(1)
    typer.echo(f"{report.head_seq}:{report.head_hash}")


@audit_app.command("tail")
def audit_tail(
    journal: JournalOpt = None,
    n: Annotated[int, typer.Option("-n", min=1, help="Nombre d'entrées.")] = 5,
) -> None:
    """Affiche les dernières entrées avec leur payload."""
    path = journal or default_journal_path(project_root())
    if not path.exists():
        typer.echo("Journal vide.")
        return
    store = AuditJournal(path)
    lines = path.read_text(encoding="utf-8").splitlines()[-n:]
    for line in lines:
        entry = json.loads(line)
        if entry.get("payload_ref"):
            entry["payload"] = store.read_payload(entry["payload_ref"])
        typer.echo(json.dumps(entry, ensure_ascii=False, indent=2))


def _echo_packs(config: Config, effective: AutonomyConfig) -> None:
    """Each pack's status and levels (ADR-043); a pack the configuration lacks fails the check."""
    try:
        packs = load_packs(PACKS_DIR)  # the folder the orchestrator reads (ADR-043)
    except PackError as exc:
        typer.echo(f"\nPacks de domaine invalides : {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo("\nPacks de domaine (ADR-043 ; seul l'utilisateur passe un pack à « actif ») :")
    for pack in packs.values():
        written = config.autonomy.domains.get(pack.id)
        levels = (
            "domaine absent"
            if written is None
            else f"écrit {written.level}, effectif {effective.domains[pack.id].level}"
        )
        status = "expérimental" if pack.experimental else "actif"
        typer.echo(f"  · {pack.id} : {status}, {levels}")
    problems = pack_problems(packs, config)
    for problem in problems:
        typer.echo(f"  ✗ {problem}", err=True)
    if problems:
        raise typer.Exit(1)


@config_app.command("check")
def config_check(
    config_dir: Annotated[Path | None, typer.Option("--config-dir")] = None,
) -> None:
    """Valide config/*.yaml, liste les fonctions bloquées par A_DEFINIR / A_VERIFIER et
    contrôle le registre des stratégies (promotion manuelle, ADR-027)."""
    directory = config_dir or project_root() / "config"
    try:
        config = load_config(directory)
    except ConfigError as exc:
        typer.echo("Configuration invalide :", err=True)
        for line in str(exc).splitlines():
            typer.echo(f"  - {line}", err=True)
        raise typer.Exit(1) from exc

    typer.echo(f"Configuration valide ({directory}), empreinte {config.digest}")
    typer.echo(f"live.yaml : enabled = {str(config.live.enabled).lower()}")
    status = config.status()
    blocked = {k: v for k, v in status.items() if v}
    available = [k for k, v in status.items() if not v]
    typer.echo(f"\nFonctions disponibles ({len(available)}) : {', '.join(available) or 'aucune'}")
    typer.echo(f"Fonctions bloquées ({len(blocked)}) :")
    for name, reasons in blocked.items():
        typer.echo(f"  ✗ {name} — {FEATURES[name].description}")
        for reason in reasons:
            typer.echo(f"      · {reason}")
    comments = [m for m in config.markers if m.in_comment]
    if comments:
        typer.echo("\nMarqueurs en commentaire (décisions à prendre, non bloquants) :")
        for marker in comments:
            typer.echo(f"  · {marker}")
    effective = effective_autonomy(config.autonomy, project_root())
    typer.echo("\nNiveaux effectifs (ADR-036 : min(niveau écrit, plus haut niveau signé)) :")
    for domain, spec in sorted(config.autonomy.domains.items()):
        level = effective.autonomy.domains[domain].level
        signed = " (signature requise)" if domain in promoted_domains(config.autonomy) else ""
        typer.echo(f"  · {domain} : écrit {spec.level}, effectif {level}{signed}")
    for problem in effective.problems:
        typer.echo(f"  ⚠ signature ignorée : {problem}")
    _echo_packs(config, effective.autonomy)
    alerts, notes = alerts_from(config, project_root(), os.environ)
    channels = ", ".join(c.channel for c in alerts.channels) or "aucun (journal et console)"
    typer.echo(f"\nCanaux d'alerte (ADR-038) : {channels}")
    for note in notes:
        typer.echo(f"  ⚠ {note}")
    _echo_memory(config)
    try:
        count, refusals = registry_errors(project_root())
    except RegistryError as exc:
        typer.echo(f"\nRegistre des stratégies invalide : {exc}", err=True)
        raise typer.Exit(1) from exc
    verdict = "promotions refusées" if refusals else "conforme"
    typer.echo(f"\nRegistre des stratégies ({count}) : {verdict}")
    for refusal in refusals:
        typer.echo(f"  ✗ {refusal}", err=True)
    if refusals:
        raise typer.Exit(1)


def _echo_memory(config: Config) -> None:
    """Where the platform reads the plugin's brain, what one read gives, each pack's scope."""
    memory = BrainMemory.from_config(config)
    typer.echo("\nMémoire (ADR-072) :")
    for line in describe(memory, memory.read(paris_today(datetime.now().astimezone()))):
        typer.echo(f"  {line}")
    for pack in sorted(config.memory.packs):
        domains = ", ".join(config.memory.packs[pack]) or "aucun"
        typer.echo(f"  · {pack} : domaines {domains}, plus les préférences générales")


@registry_app.command("validate")
def registry_validate(
    path: Annotated[
        Path | None, typer.Argument(help="Dossier d'un plugin, ou plugins/ par défaut.")
    ] = None,
) -> None:
    """Valide les manifestes plugin.yaml (annexe C.1) et refuse les plugins non conformes."""
    target = path or project_root() / "plugins"
    if (target / "plugin.yaml").exists():
        reports = [validate_plugin(target)]
    else:
        result = validate_all(target)
        reports = result.accepted + result.refused
    if not reports:
        typer.echo(f"Aucun plugin dans {target}.")
        return
    refused = 0
    for report in reports:
        name = report.plugin_id or report.directory.name
        if report.ok:
            typer.echo(f"ACCEPTÉ  {name}")
        else:
            refused += 1
            typer.echo(f"REFUSÉ   {name}")
            for error in report.errors:
                typer.echo(f"    - {error}")
        for warning in report.warnings:
            typer.echo(f"    avertissement : {warning}")
    if refused:
        raise typer.Exit(1)


def run() -> None:
    """The ``cerveau`` command. Its output is UTF-8 even through a pipe, where Windows would
    write cp1252 and fail on « → » (B227)."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")
    app()


if __name__ == "__main__":
    run()

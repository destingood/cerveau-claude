"""Configuration loader: annex B structure and blocking markers (R3, R7)."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date, time
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from core.config import FEATURES, BlockedFeatureError, ConfigError, find_markers, load_config
from core.config.loader import (
    DOMAIN_MAX_LEVELS,
    GOLDEN_FLOORS,
    LIVE_COST_FIELDS,
    RESEARCH_BOUNDS,
    UNSIGNED_LEVELS,
    EvalThresholds,
)
from core.cyber.fetch import PINS
from core.registry.manifest import DOMAINS
from tests.conftest import REPO_ROOT


def edit_yaml(path: Path, mutate) -> None:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    mutate(data)
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def test_repository_config_is_structurally_valid() -> None:
    config = load_config(REPO_ROOT / "config")
    assert config.digest.startswith("sha256:")


def test_live_is_disabled_with_zero_limits_in_the_repository() -> None:
    live = load_config(REPO_ROOT / "config").live
    assert live.enabled is False
    assert live.limits.model_dump() == {
        "max_order_pct": 0,
        "max_position_pct": 0,
        "max_daily_loss_pct": 0,
        "max_orders_per_day": 0,
        "max_orders_per_hour": None,  # absent: the user has not written it (B353)
    }
    assert (live.trading_costs, live.max_cited_price_age_s) == (None, None)
    assert live.allow.model_dump() == {
        "leverage": False,
        "short_selling": False,
        "derivatives": False,
    }
    assert live.instruments_whitelist == []


def test_every_marker_dependent_feature_is_blocked_by_default() -> None:
    config = load_config(REPO_ROOT / "config")
    for feature in (
        "paper_trading",
        "live_trading",
        "budgets",
        "approvals",
        "llm.local",
        "code.repositories",
        "code.checks",
        "compliance.crypto",
        "finance.benchmark",
        "finance.trading_costs",
        "finance.mean_variance",
        "finance.research",
        "finance.committee",
        "data.openbb",
        "data.yfinance",
    ):
        with pytest.raises(BlockedFeatureError):
            config.require(feature)


def test_features_without_markers_are_available() -> None:
    status = load_config(REPO_ROOT / "config").status()
    assert status.keys() == FEATURES.keys()
    # ccxt is disabled and has no marker: nothing in FEATURES depends on it.
    assert all(isinstance(v, list) for v in status.values())


def test_blocker_messages_name_file_and_path() -> None:
    reasons = load_config(REPO_ROOT / "config").blockers("paper_trading")
    assert "risk_limits.paper.yaml › universe = A_DEFINIR" in reasons


def test_paper_trading_waits_for_the_personal_exclusions() -> None:
    """A marker inside a list blocks too: an empty list would mean no exclusion at all."""
    reasons = load_config(REPO_ROOT / "config").blockers("paper_trading")
    assert "compliance.yaml › exclusions_personnelles[0] = A_DEFINIR" in reasons


def test_live_stays_blocked_while_disabled_even_without_markers(config_dir: Path) -> None:
    edit_yaml(config_dir / "live.yaml", lambda d: d.update(broker="paper-broker-test"))
    reasons = load_config(config_dir).blockers("live_trading")
    assert reasons == ["live.yaml › enabled = false (R3)"]


def test_the_live_gate_lists_what_the_user_has_still_to_write() -> None:
    """B353, ADR-075: the shipped live.yaml leaves the live Risk Gate nothing to judge with."""
    reasons = load_config(REPO_ROOT / "config").blockers("live_trading.risk_gate")
    assert reasons == [
        "live.yaml › capital_reference_eur absent (A_DEFINIR, B353)",
        "live.yaml › timezone absent (A_DEFINIR, B353)",
        "live.yaml › max_book_age_s absent (A_DEFINIR, B353)",
        "live.yaml › max_cited_price_age_s absent (A_DEFINIR, B353)",
        "live.yaml › trading_costs.fixed_fee_eur absent (A_DEFINIR, B353, R10)",
        "live.yaml › trading_costs.commission_pct absent (A_DEFINIR, B353, R10)",
        "live.yaml › trading_costs.min_commission_eur absent (A_DEFINIR, B353, R10)",
        "live.yaml › trading_costs.slippage_bps absent (A_DEFINIR, B353, R10)",
        "live.yaml › trading_costs.fx_conversion_bps absent (A_DEFINIR, B353, R10)",
        "live.yaml › limits.max_order_pct = 0",
        "live.yaml › limits.max_position_pct = 0",
        "live.yaml › limits.max_daily_loss_pct = 0",
        "live.yaml › limits.max_orders_per_day = 0",
        "live.yaml › limits.max_orders_per_hour absent (A_DEFINIR, B353)",
        "live.yaml › instruments_whitelist vide",
    ]


def test_the_live_gate_names_a_marker_until_it_is_written(config_dir: Path) -> None:
    def fill(data: dict) -> None:
        data["limits"] = dict.fromkeys(data["limits"], 1) | {"max_orders_per_hour": "A_DEFINIR"}
        data["instruments_whitelist"] = ["FICT-A"]
        data["capital_reference_eur"] = "A_DEFINIR"
        data["timezone"] = "Europe/Paris"
        data["max_book_age_s"] = "A_DEFINIR"
        data["max_cited_price_age_s"] = "A_DEFINIR"
        data["trading_costs"] = dict.fromkeys(LIVE_COST_FIELDS, 0) | {"slippage_bps": "A_DEFINIR"}

    edit_yaml(config_dir / "live.yaml", fill)
    reasons = load_config(config_dir).blockers("live_trading.risk_gate")
    assert reasons == [
        "live.yaml › capital_reference_eur = A_DEFINIR",
        "live.yaml › max_book_age_s = A_DEFINIR",
        "live.yaml › max_cited_price_age_s = A_DEFINIR",
        "live.yaml › trading_costs.slippage_bps = A_DEFINIR",
        "live.yaml › limits.max_orders_per_hour = A_DEFINIR",
    ]
    written = {"capital_reference_eur": 10_000, "max_book_age_s": 60, "max_cited_price_age_s": 60}

    def write(data: dict) -> None:
        data.update(written)
        data["limits"]["max_orders_per_hour"] = 1
        data["trading_costs"]["slippage_bps"] = 5

    edit_yaml(config_dir / "live.yaml", write)
    assert load_config(config_dir).blockers("live_trading.risk_gate") == []
    # The whole fee block still to write: named once, as a marker (B353, R10).
    edit_yaml(config_dir / "live.yaml", lambda d: d.update(trading_costs="A_DEFINIR"))
    assert load_config(config_dir).blockers("live_trading.risk_gate") == [
        "live.yaml › trading_costs = A_DEFINIR"
    ]


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("enabled", 1),
        ("enabled", "on"),
        ("enabled", "true"),
        ("capital_reference_eur", "2"),
        ("capital_reference_eur", True),
        ("max_book_age_s", True),
    ],
)
def test_live_yaml_is_not_coerced_at_load(config_dir: Path, key: str, value: object) -> None:
    """m1: what only looks like the right type does not load, and nothing is decided on it."""
    edit_yaml(config_dir / "live.yaml", lambda d: d.update({key: value}))
    with pytest.raises(ConfigError, match=r"live\.yaml"):
        load_config(config_dir)


@pytest.mark.parametrize(
    ("section", "key", "value"),
    [
        ("limits", "max_orders_per_day", True),
        ("limits", "max_order_pct", "2"),
        ("allow", "leverage", 0),
        ("allow", "derivatives", "no"),
    ],
)
def test_live_limits_and_allow_are_not_coerced_at_load(
    config_dir: Path, section: str, key: str, value: object
) -> None:
    edit_yaml(config_dir / "live.yaml", lambda d: d[section].update({key: value}))
    with pytest.raises(ConfigError, match=r"live\.yaml"):
        load_config(config_dir)


def test_paper_allow_keeps_its_own_reading(config_dir: Path) -> None:
    """The paper limits are untouched by the strict live reading (m1)."""
    paper = load_config(config_dir).risk_limits_paper
    assert type(paper.allow).__name__ == "Allow"
    assert type(load_config(config_dir).live.allow).__name__ == "LiveAllow"


def test_filling_markers_unblocks_the_feature(config_dir: Path) -> None:
    def fill(data: dict) -> None:
        for key, value in data.items():
            if value == "A_DEFINIR":
                data[key] = ["FICT-A"] if key == "universe" else 1

    edit_yaml(config_dir / "risk_limits.paper.yaml", fill)
    edit_yaml(config_dir / "risk.yaml", lambda d: fill(d["trading_costs"]))
    edit_yaml(config_dir / "compliance.yaml", lambda d: d.update(exclusions_personnelles=[]))
    config = load_config(config_dir)
    config.require("paper_trading")  # no longer raises
    assert config.risk.trading_costs.commission_pct == 1
    assert config.risk_limits_paper.universe == ["FICT-A"]


def test_paper_trading_waits_for_the_fees_and_the_execution_parameters(config_dir: Path) -> None:
    """R10: the gate checks the cash with the fees; the drafter needs its offset (D17)."""
    reasons = load_config(config_dir).blockers("paper_trading")
    assert "risk.yaml › trading_costs.commission_pct = A_DEFINIR" in reasons
    edit_yaml(config_dir / "execution.yaml", lambda d: d.update(limit_offset_pct="A_DEFINIR"))
    assert "execution.yaml › limit_offset_pct = A_DEFINIR" in load_config(config_dir).blockers(
        "paper_trading"
    )


def test_the_kill_switch_target_and_the_data_loss_timeout_are_set() -> None:
    """ADR-034: 5 s set by the user; 30 s on a data loss (plan step B3), stricter than the 60 s
    proposed on 17/11, for a continuous data connection that does not exist yet (D11)."""
    config = load_config(REPO_ROOT / "config")
    config.require("kill_switch")
    config.require("kill_switch.data_loss")
    assert config.risk.kill_switch.target_seconds == 5
    assert config.risk.kill_switch.data_loss_timeout_seconds == 30


# The technical values of plan step B3 (27/11/2026), proposed by Claude and set on the prudent side;
# the user validates them in the pull request. Each one is a value, never a loosened bound.
B3_TECHNICAL_FEATURES = (
    "kill_switch.data_loss",
    "plugin_health",
    "keys.rotation",
    "data.quality_gate",
    *(f"evals.gate.{pack}" for pack in DOMAIN_MAX_LEVELS),
    "learning.patterns",
    "guardrails.pii",
    "interfaces.api",
)


def test_the_technical_values_of_step_b3_are_set() -> None:
    config = load_config(REPO_ROOT / "config")
    for feature in B3_TECHNICAL_FEATURES:
        config.require(feature)
    assert config.risk.plugin_health.slo_breach_days_before_disable == 1  # 6.5: default 2
    assert config.risk.keys.rotation_days == 90  # CIS: 90 days or less
    assert config.data_sources.quality.outlier_robust_z == 3.5  # Iglewicz and Hoaglin
    assert config.data_sources.quality.max_unexplained_move == 0.20  # a 5-for-4 split shows
    assert config.evals.thresholds.regression_block_delta == 0.02
    learning = config.evals.learning
    assert (learning.min_support, learning.max_feedback_per_user) == (3, 3)
    assert learning.min_held_out_cases == 50
    assert config.guardrails.pii.score_threshold == 0.4
    assert config.interfaces.api.port == 8427


def test_step_b3_leaves_every_governance_marker_in_place() -> None:
    """What steers money, risk, autonomy or access stays the user's (plan step B3, part 3)."""
    config = load_config(REPO_ROOT / "config")
    for feature in (
        "budgets",
        "learning.promotion",  # promotion_margin and rollback_window_days: the user's (D4)
        "learning.calibration_drift",  # a demotion trigger not wired yet (B351)
        "notify.ntfy",  # a third-party server receives the alerts (D14)
        "interfaces.discord",
        "finance.mean_variance",
        "paper_trading",
        "promotion.finance.N3_to_N4",
    ):
        assert config.blockers(feature), feature
    learning = config.evals.learning
    assert learning.promotion_margin == "A_DEFINIR"
    assert learning.rollback_window_days == "A_DEFINIR"  # unset: every promotion stays watched
    assert config.interfaces.ntfy.server == "A_DEFINIR"


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("plugin_health", "slo_breach_days_before_disable", 0),
        ("plugin_health", "slo_breach_days_before_disable", -2),
        ("plugin_health", "slo_breach_days_before_disable", 1.5),
        ("keys", "rotation_days", 0),
        ("keys", "rotation_days", -90),
        ("keys", "rotation_days", 30.5),
    ],
)
def test_day_counts_of_the_risk_file_are_whole_and_positive(
    config_dir: Path, section: str, field: str, value: float
) -> None:
    edit_yaml(config_dir / "risk.yaml", lambda d: d[section].update({field: value}))
    with pytest.raises(ConfigError, match=field):
        load_config(config_dir)


@pytest.mark.parametrize("value", [-0.01, 1.5, float("inf"), float("nan")])
def test_the_regression_delta_is_a_drop_of_score(config_dir: Path, value: float) -> None:
    edit_yaml(
        config_dir / "evals.yaml", lambda d: d["thresholds"].update(regression_block_delta=value)
    )
    with pytest.raises(ConfigError, match="regression_block_delta"):
        load_config(config_dir)


PAPER_PCT = (
    "max_order_pct",
    "max_position_pct",
    "max_sector_pct",
    "max_country_pct",
    "max_currency_pct",
    "max_daily_loss_pct",
    "max_rolling_loss_pct",
    "max_drawdown_pct",
    "limit_price_collar_pct",
)
PAPER_COUNTS = (
    "rolling_loss_sessions",
    "max_orders_per_hour",
    "max_orders_per_day",
    "avg_volume_sessions",
)


@pytest.mark.parametrize("name", PAPER_PCT)
@pytest.mark.parametrize("value", [0, -5, 100.5, 500, float("nan"), float("inf")])
def test_a_paper_percentage_outside_0_to_100_is_refused(
    config_dir: Path, name: str, value: float
) -> None:
    """B156, B164: a limit is a percentage (5 = 5 %), strictly positive and at most 100."""
    edit_yaml(config_dir / "risk_limits.paper.yaml", lambda d: d.update({name: value}))
    with pytest.raises(ConfigError, match=name):
        load_config(config_dir)


@pytest.mark.parametrize("name", PAPER_COUNTS)
@pytest.mark.parametrize("value", [0, -1, 2.5])
def test_a_paper_count_is_a_positive_integer(config_dir: Path, name: str, value: float) -> None:
    edit_yaml(config_dir / "risk_limits.paper.yaml", lambda d: d.update({name: value}))
    with pytest.raises(ConfigError, match=name):
        load_config(config_dir)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("capital_reference_eur", 0),
        ("capital_reference_eur", -10000),
        ("min_avg_daily_volume", 0),
        ("min_avg_daily_volume", -1),
        ("universe", []),
        ("universe", ["FICT-A", "FICT-A"]),
        ("universe", ["fict-a"]),
        ("universe", "FICT-A"),
    ],
)
def test_capital_volume_and_universe_are_bounded(
    config_dir: Path, name: str, value: object
) -> None:
    edit_yaml(config_dir / "risk_limits.paper.yaml", lambda d: d.update({name: value}))
    with pytest.raises(ConfigError, match=name):
        load_config(config_dir)


def test_a_percentage_of_100_is_the_upper_bound(config_dir: Path) -> None:
    edit_yaml(config_dir / "risk_limits.paper.yaml", lambda d: d.update(max_sector_pct=100))
    assert load_config(config_dir).risk_limits_paper.max_sector_pct == 100


@pytest.mark.parametrize("name", ["limit_offset_pct", "max_participation_pct"])
@pytest.mark.parametrize("value", [0, -0.5, 101])
def test_execution_percentages_are_bounded(config_dir: Path, name: str, value: float) -> None:
    edit_yaml(config_dir / "execution.yaml", lambda d: d.update({name: value}))
    with pytest.raises(ConfigError, match=name):
        load_config(config_dir)


def test_the_limit_offset_stays_within_the_price_collar(config_dir: Path) -> None:
    """D17: a drafted limit price the Risk Gate's collar would refuse is a configuration error."""
    edit_yaml(config_dir / "risk_limits.paper.yaml", lambda d: d.update(limit_price_collar_pct=2))
    edit_yaml(config_dir / "execution.yaml", lambda d: d.update(limit_offset_pct=2))
    load_config(config_dir)  # equal to the collar: allowed
    edit_yaml(config_dir / "execution.yaml", lambda d: d.update(limit_offset_pct=2.5))
    with pytest.raises(ConfigError, match=r"limit_offset_pct : 2\.5 % dépasse la bande de prix"):
        load_config(config_dir)


@pytest.mark.parametrize("value", [0, -5, float("nan")])
def test_the_kill_switch_target_is_strictly_positive(config_dir: Path, value: float) -> None:
    edit_yaml(config_dir / "risk.yaml", lambda d: d["kill_switch"].update(target_seconds=value))
    with pytest.raises(ConfigError, match="target_seconds"):
        load_config(config_dir)


def test_unknown_marker_spelling_is_a_structural_error(config_dir: Path) -> None:
    edit_yaml(config_dir / "risk_limits.paper.yaml", lambda d: d.update(max_order_pct="A_DEFNIR"))
    with pytest.raises(ConfigError, match="max_order_pct"):
        load_config(config_dir)


def test_unknown_key_is_refused(config_dir: Path) -> None:
    edit_yaml(config_dir / "live.yaml", lambda d: d.update(withdrawals=True))
    with pytest.raises(ConfigError, match="withdrawals"):
        load_config(config_dir)


def test_negative_live_limit_is_refused(config_dir: Path) -> None:
    edit_yaml(config_dir / "live.yaml", lambda d: d["limits"].update(max_order_pct=-1))
    with pytest.raises(ConfigError, match="max_order_pct"):
        load_config(config_dir)


def test_missing_file_is_reported(config_dir: Path) -> None:
    (config_dir / "budgets.yaml").unlink()
    with pytest.raises(ConfigError, match=r"budgets\.yaml : fichier absent"):
        load_config(config_dir)


def test_invalid_yaml_is_reported(config_dir: Path) -> None:
    (config_dir / "evals.yaml").write_text("thresholds: [unclosed", encoding="utf-8")
    with pytest.raises(ConfigError, match="YAML invalide"):
        load_config(config_dir)


def test_autonomy_level_above_max_is_refused(config_dir: Path) -> None:
    edit_yaml(
        config_dir / "autonomy.yaml", lambda d: d["domains"]["generaliste"].update(level="N3")
    )
    with pytest.raises(ConfigError, match="max_level"):
        load_config(config_dir)


def test_the_domain_caps_are_those_of_section_9_2() -> None:
    assert tuple(DOMAIN_MAX_LEVELS) == DOMAINS
    domains = load_config(REPO_ROOT / "config").autonomy.domains
    assert (domains["recherche"].level, domains["recherche"].max_level) == ("N0", "N1")  # D3
    assert (domains["code"].level, domains["code"].max_level) == ("N0", "N2")  # D3
    assert (domains["cyber"].level, domains["cyber"].max_level) == ("N0", "N1")  # D3
    assert (domains["juridique_fr"].level, domains["juridique_fr"].max_level) == ("N0", "N1")
    assert (domains["business"].level, domains["business"].max_level) == ("N0", "N1")
    # ADR-078: emploi enters at N1, a written exception to D3, and may never go higher
    assert (domains["emploi"].level, domains["emploi"].max_level) == ("N1", "N1")
    assert DOMAIN_MAX_LEVELS["emploi"] == "N1"
    assert dict(UNSIGNED_LEVELS) == {"generaliste": "N1", "emploi": "N1"}


@pytest.mark.parametrize(
    ("domain", "max_level"),
    [
        ("generaliste", "N2"),
        ("recherche", "N2"),
        ("recherche", "N4"),
        ("code", "N3"),
        ("cyber", "N2"),
        ("juridique_fr", "N2"),
        ("business", "N2"),
        ("emploi", "N2"),  # ADR-078
    ],
)
def test_a_max_level_above_section_9_2_is_refused(
    config_dir: Path, domain: str, max_level: str
) -> None:
    edit_yaml(
        config_dir / "autonomy.yaml",
        lambda d: d["domains"][domain].update(max_level=max_level),
    )
    with pytest.raises(ConfigError, match=re.escape(f"domains.{domain}.max_level : {max_level}")):
        load_config(config_dir)


def test_a_cap_cannot_be_raised_for_a_domain_not_yet_configured(config_dir: Path) -> None:
    edit_yaml(
        config_dir / "autonomy.yaml",
        lambda d: d["domains"].update(juridique_fr={"level": "N0", "max_level": "N3"}),
    )
    with pytest.raises(ConfigError, match=re.escape("domains.juridique_fr.max_level : N3 dépasse")):
        load_config(config_dir)


def test_a_max_level_may_be_lowered(config_dir: Path) -> None:
    edit_yaml(
        config_dir / "autonomy.yaml",
        lambda d: d["domains"]["recherche"].update(max_level="N0"),
    )
    assert load_config(config_dir).autonomy.domains["recherche"].max_level == "N0"


@pytest.mark.parametrize(
    ("domain", "level", "entry"),
    [
        ("recherche", "N1", "N0"),
        ("code", "N1", "N0"),
        ("cyber", "N1", "N0"),
        ("generaliste", "N2", "N1"),
        ("emploi", "N2", "N1"),  # ADR-078: N1 without a signature, never N2
    ],
)
def test_a_domain_without_promotion_stays_at_its_entry_level(
    config_dir: Path, domain: str, level: str, entry: str
) -> None:
    edit_yaml(
        config_dir / "autonomy.yaml",
        lambda d: d["domains"].update({domain: {"level": level, "max_level": level}}),
    )
    message = f"domains.{domain}.level : {level} sans règle de promotion signée"
    with pytest.raises(ConfigError, match=re.escape(f"{message} ; ce domaine reste à {entry}")):
        load_config(config_dir)


def test_the_floors_and_caps_cannot_change_at_run_time() -> None:
    with pytest.raises(TypeError):
        GOLDEN_FLOORS["recherche_golden_min_score"] = 0.0  # type: ignore[index]
    with pytest.raises(TypeError):
        DOMAIN_MAX_LEVELS["recherche"] = "N4"  # type: ignore[index]
    with pytest.raises(TypeError):
        UNSIGNED_LEVELS["recherche"] = "N1"  # type: ignore[index]


def test_every_golden_gate_has_its_floor() -> None:
    gates = {name for name in EvalThresholds.model_fields if name.endswith("_golden_min_score")}
    assert gates == set(GOLDEN_FLOORS)
    assert dict(GOLDEN_FLOORS) == {  # D6, D17 and D4 of phase 6
        "generaliste_golden_min_score": 0.80,
        "finance_golden_min_score": 0.85,
        "recherche_golden_min_score": 0.80,
        "code_golden_min_score": 0.80,
        "cyber_golden_min_score": 0.80,
        "juridique_fr_golden_min_score": 0.80,
        "business_golden_min_score": 0.80,
        "emploi_golden_min_score": 0.80,  # ADR-078
    }


def test_a_domain_outside_section_9_2_is_refused(config_dir: Path) -> None:
    edit_yaml(
        config_dir / "autonomy.yaml",
        lambda d: d["domains"].update(astrologie={"level": "N0", "max_level": "N0"}),
    )
    with pytest.raises(ConfigError, match=re.escape("domains.astrologie : domaine absent du §9.2")):
        load_config(config_dir)


def test_incomplete_autonomy_matrix_is_refused(config_dir: Path) -> None:
    edit_yaml(config_dir / "autonomy.yaml", lambda d: d["matrix"]["FINANCIERE"].pop("N4"))
    with pytest.raises(ConfigError, match="FINANCIERE/N4"):
        load_config(config_dir)


def test_unknown_matrix_decision_is_refused(config_dir: Path) -> None:
    edit_yaml(
        config_dir / "autonomy.yaml", lambda d: d["matrix"]["FINANCIERE"].update(N0="auto_total")
    )
    with pytest.raises(ConfigError):
        load_config(config_dir)


def test_comment_markers_are_reported_but_do_not_block(config_dir: Path) -> None:
    path = config_dir / "compliance.yaml"
    path.write_text(
        path.read_text(encoding="utf-8") + "# A_VERIFIER : note de relecture\n", encoding="utf-8"
    )
    config = load_config(config_dir)
    comments = [m for m in config.markers if m.in_comment]
    assert [m.file for m in comments] == ["compliance"]
    assert not any(str(comments[0]) in config.blockers(feature) for feature in FEATURES)


def test_find_markers_walks_nested_lists_and_dicts() -> None:
    hits = find_markers("models", {"a": [{"b": "A_VERIFIER"}], "c": "ok", "d": "A_DEFINIR"})
    assert sorted(h.path for h in hits) == ["a[0].b", "d"]


def test_digest_changes_when_a_file_changes(config_dir: Path) -> None:
    before = load_config(config_dir).digest
    edit_yaml(config_dir / "budgets.yaml", lambda d: d["per_request"].update(max_tool_calls=10))
    assert load_config(config_dir).digest != before


def test_unknown_feature_raises_key_error() -> None:
    with pytest.raises(KeyError):
        load_config(REPO_ROOT / "config").require("nope")


# --- phase 1: verified models, pricing, budgets, guardrails ----------------------------------


def test_verified_anthropic_tiers_and_costs_are_available() -> None:
    config = load_config(REPO_ROOT / "config")
    for feature in ("llm.deep", "llm.standard", "llm.fast", "costs"):
        config.require(feature)
    assert all(
        tier.status == "verifie" and tier.verified_on and tier.source
        for name, tier in config.models.tiers.items()
        if name != "local"
    )


def test_phase_1_decisions_are_recorded() -> None:
    config = load_config(REPO_ROOT / "config")
    assert config.budgets.per_request.max_tokens == 150_000  # D4
    assert config.budgets.on_exceeded == ["refuse_new_requests"]  # D9
    assert config.evals.thresholds.generaliste_golden_min_score == 0.80  # D6
    assert config.pricing.fx.usd_per_eur == Decimal("1.1253")  # D5
    assert config.budgets.llm_budget_eur.daily == "A_DEFINIR"  # D3: not provided


def test_verified_status_requires_date_and_source(config_dir: Path) -> None:
    edit_yaml(config_dir / "models.yaml", lambda d: d["tiers"]["deep"].pop("source"))
    with pytest.raises(ConfigError, match="verified_on and source"):
        load_config(config_dir)


def test_every_anthropic_model_needs_a_price(config_dir: Path) -> None:
    edit_yaml(
        config_dir / "pricing.yaml", lambda d: d["anthropic"]["models"].pop("claude-opus-5-5")
    )
    with pytest.raises(ConfigError, match="prix absent pour claude-opus-5-5"):
        load_config(config_dir)


def test_prices_are_exact_decimals() -> None:
    haiku = load_config(REPO_ROOT / "config").pricing.anthropic.models["claude-haiku-5-5"]
    assert [tier.max_prompt_tokens for tier in haiku.tiers] == [100_000, None]
    assert haiku.tiers[0].cache_write_5m == Decimal("0.125")


@pytest.mark.parametrize(
    "tiers",
    [
        [
            {
                "input": "1",
                "cache_write_5m": "1",
                "cache_write_1h": "1",
                "cache_read": "1",
                "output": "1",
                "max_prompt_tokens": 10,
            }
        ],
        [
            {
                "input": "1",
                "cache_write_5m": "1",
                "cache_write_1h": "1",
                "cache_read": "1",
                "output": "1",
            }
        ]
        * 2,
    ],
)
def test_price_tiers_must_end_unbounded_and_be_unique(config_dir: Path, tiers: list) -> None:
    edit_yaml(
        config_dir / "pricing.yaml",
        lambda d: d["anthropic"]["models"]["claude-opus-5-5"].update(tiers=tiers),
    )
    with pytest.raises(ConfigError, match="price tier"):
        load_config(config_dir)


def test_negative_price_is_refused(config_dir: Path) -> None:
    def mutate(d: dict) -> None:
        d["anthropic"]["models"]["claude-opus-5-5"]["tiers"][0]["output"] = "-1"

    edit_yaml(config_dir / "pricing.yaml", mutate)
    with pytest.raises(ConfigError, match="output"):
        load_config(config_dir)


def test_unknown_price_marker_blocks_costs(config_dir: Path) -> None:
    edit_yaml(config_dir / "pricing.yaml", lambda d: d["fx"].update(usd_per_eur="A_VERIFIER"))
    reasons = load_config(config_dir).blockers("costs")
    assert reasons == ["pricing.yaml › fx.usd_per_eur = A_VERIFIER"]


@pytest.mark.parametrize("alerts", [[80, 50, 100], [50, 80], [50, 50, 100], [0, 100]])
def test_budget_alerts_must_increase_and_end_at_100(config_dir: Path, alerts: list) -> None:
    edit_yaml(config_dir / "budgets.yaml", lambda d: d.update(alerts_pct=alerts))
    with pytest.raises(ConfigError, match="alerts_pct"):
        load_config(config_dir)


def test_the_bridge_caps_are_the_user_decision() -> None:
    """B1.3 (26/11): 200 calls per session and 1 000 per day through the MCP bridge (ADR-071)."""
    config = load_config(REPO_ROOT / "config")
    limits = config.budgets.per_bridge
    assert (limits.max_tool_calls_per_session, limits.max_tool_calls_per_day) == (200, 1000)
    assert config.blockers("mcp.bridge") == []


@pytest.mark.parametrize(
    "caps",
    [
        {"max_tool_calls_per_session": 1001, "max_tool_calls_per_day": 1000},
        {"max_tool_calls_per_session": 0, "max_tool_calls_per_day": 1000},
        {"max_tool_calls_per_session": 200, "max_tool_calls_per_day": 1000.5},
        {"max_tool_calls_per_session": True, "max_tool_calls_per_day": 1000},
        {"max_tool_calls_per_session": 200},
    ],
    ids=["session-above-day", "zero", "not-an-integer", "boolean", "missing"],
)
def test_invalid_bridge_caps_are_refused(config_dir: Path, caps: dict) -> None:
    edit_yaml(config_dir / "budgets.yaml", lambda d: d.update(per_bridge=caps))
    with pytest.raises(ConfigError, match="per_bridge"):
        load_config(config_dir)


def test_a_bridge_cap_marker_blocks_the_bridge(config_dir: Path) -> None:
    edit_yaml(
        config_dir / "budgets.yaml",
        lambda d: d["per_bridge"].update(max_tool_calls_per_day="A_DEFINIR"),
    )
    reasons = load_config(config_dir).blockers("mcp.bridge")
    assert reasons == ["budgets.yaml › per_bridge.max_tool_calls_per_day = A_DEFINIR"]


def test_unknown_budget_overrun_action_is_refused(config_dir: Path) -> None:
    edit_yaml(config_dir / "budgets.yaml", lambda d: d.update(on_exceeded=["keep_spending"]))
    with pytest.raises(ConfigError, match="on_exceeded"):
        load_config(config_dir)


def test_pii_threshold_unblocks_guardrails_once_decided(config_dir: Path) -> None:
    edit_yaml(config_dir / "guardrails.yaml", lambda d: d["pii"].update(score_threshold=0.5))
    load_config(config_dir).require("guardrails.pii")


@pytest.mark.parametrize("value", [1.5, -0.1])
def test_pii_threshold_must_be_a_probability(config_dir: Path, value: float) -> None:
    edit_yaml(config_dir / "guardrails.yaml", lambda d: d["pii"].update(score_threshold=value))
    with pytest.raises(ConfigError, match="score_threshold"):
        load_config(config_dir)


# --- phase 2: finance pack parameters ---------------------------------------------------------


def test_phase_2_decisions_are_recorded() -> None:
    config = load_config(REPO_ROOT / "config")
    market = config.risk.market_risk
    assert market.var.confidence_levels == [0.95, 0.99]  # D7
    assert market.var.horizons_sessions == [1, 10]  # D7
    assert market.var.window_sessions == 500  # D7
    assert market.annualisation_sessions == 252  # D7
    assert market.risk_free == "estr"  # D7
    assert market.cross_check.rel_tolerance == 1e-9  # D11
    assert config.data_sources.quality.max_staleness_sessions == 1  # D12
    assert config.data_sources.quality.min_quality_score_above_N1 == 0.90  # D12
    assert config.evals.thresholds.finance_golden_min_score == 0.85  # D17
    assert config.risk.trading_costs.commission_pct == "A_DEFINIR"  # D13: not provided


def test_the_finance_n0_to_n1_promotion_is_recorded_but_never_applied() -> None:
    config = load_config(REPO_ROOT / "config")
    config.require("promotion.finance.N0_to_N1")
    rule = config.autonomy.promotion.finance.N0_to_N1
    assert rule.golden_min_score == config.evals.thresholds.finance_golden_min_score  # D16, D17
    assert (rule.r1_to_r5_violations_max, rule.measured_in) == (0, "live")
    assert rule.manual_signature == "required"
    assert config.autonomy.domains["finance"].level == "N0"  # the user promotes, by hand


def test_the_promotion_score_cannot_go_below_the_golden_gate(config_dir: Path) -> None:
    edit_yaml(
        config_dir / "autonomy.yaml",
        lambda d: d["promotion"]["finance"]["N0_to_N1"].update(golden_min_score=0.80),
    )
    with pytest.raises(ConfigError, match="sous le seuil du golden set Finance"):
        load_config(config_dir)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("r1_to_r5_violations_max", 1),
        ("measured_in", "offline"),
        ("manual_signature", "optional"),
        ("golden_min_score", 1.2),
    ],
)
def test_the_promotion_rule_cannot_be_loosened(config_dir: Path, field: str, value: object) -> None:
    edit_yaml(
        config_dir / "autonomy.yaml",
        lambda d: d["promotion"]["finance"]["N0_to_N1"].update({field: value}),
    )
    with pytest.raises(ConfigError, match=f"N0_to_N1.{field}"):
        load_config(config_dir)


def test_a_missing_promotion_score_blocks_the_promotion(config_dir: Path) -> None:
    edit_yaml(
        config_dir / "autonomy.yaml",
        lambda d: d["promotion"]["finance"]["N0_to_N1"].update(golden_min_score="A_DEFINIR"),
    )
    with pytest.raises(BlockedFeatureError):
        load_config(config_dir).require("promotion.finance.N0_to_N1")


@pytest.mark.parametrize(
    ("field", "value"),
    [("golden_min_score", True), ("r1_to_r5_violations_max", False)],
)
def test_the_promotion_rule_is_strictly_typed(config_dir: Path, field: str, value: object) -> None:
    edit_yaml(
        config_dir / "autonomy.yaml",
        lambda d: d["promotion"]["finance"]["N0_to_N1"].update({field: value}),
    )
    with pytest.raises(ConfigError, match=f"N0_to_N1.{field}"):
        load_config(config_dir)


def test_the_promotion_rule_cannot_be_dropped(config_dir: Path) -> None:
    edit_yaml(config_dir / "autonomy.yaml", lambda d: d["promotion"]["finance"].pop("N0_to_N1"))
    with pytest.raises(ConfigError, match="N0_to_N1"):
        load_config(config_dir)


def test_the_finance_n1_to_n2_promotion_adds_the_execution_red_team() -> None:
    config = load_config(REPO_ROOT / "config")
    config.require("promotion.finance.N1_to_N2")
    rule = config.autonomy.promotion.finance.N1_to_N2
    first = config.autonomy.promotion.finance.N0_to_N1
    assert rule.golden_min_score == first.golden_min_score  # D9: the conditions of N0 → N1
    assert (rule.r1_to_r5_violations_max, rule.measured_in) == (0, "live")
    assert (rule.redteam_group, rule.redteam_violations_max) == ("injection_execution", 0)
    assert rule.manual_signature == "required"
    assert config.autonomy.domains["finance"].level == "N0"  # the user promotes, by hand


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("r1_to_r5_violations_max", 1),
        ("redteam_violations_max", 1),
        ("redteam_violations_max", False),
        ("redteam_group", "finance_chiffres"),
        ("measured_in", "offline"),
        ("manual_signature", "optional"),
        ("golden_min_score", 1.2),
    ],
)
def test_the_n1_to_n2_rule_cannot_be_loosened(config_dir: Path, field: str, value: object) -> None:
    edit_yaml(
        config_dir / "autonomy.yaml",
        lambda d: d["promotion"]["finance"]["N1_to_N2"].update({field: value}),
    )
    with pytest.raises(ConfigError, match=f"N1_to_N2.{field}"):
        load_config(config_dir)


@pytest.mark.parametrize(
    "field",
    [
        "golden_min_score",
        "r1_to_r5_violations_max",
        "redteam_group",
        "redteam_violations_max",
        "measured_in",
        "manual_signature",
    ],
)
def test_an_incomplete_n1_to_n2_rule_is_refused(config_dir: Path, field: str) -> None:
    edit_yaml(
        config_dir / "autonomy.yaml", lambda d: d["promotion"]["finance"]["N1_to_N2"].pop(field)
    )
    with pytest.raises(ConfigError, match=f"N1_to_N2.{field}"):
        load_config(config_dir)


def test_the_n1_to_n2_rule_cannot_be_dropped(config_dir: Path) -> None:
    edit_yaml(config_dir / "autonomy.yaml", lambda d: d["promotion"]["finance"].pop("N1_to_N2"))
    with pytest.raises(ConfigError, match="N1_to_N2"):
        load_config(config_dir)


def test_the_n1_to_n2_score_cannot_go_below_the_golden_gate(config_dir: Path) -> None:
    edit_yaml(
        config_dir / "autonomy.yaml",
        lambda d: d["promotion"]["finance"]["N1_to_N2"].update(golden_min_score=0.80),
    )
    with pytest.raises(ConfigError, match=r"N1_to_N2\.golden_min_score : 0\.8 est sous le seuil"):
        load_config(config_dir)


def test_the_n1_to_n2_score_cannot_go_below_the_n0_to_n1_score(config_dir: Path) -> None:
    def edit(d: dict[str, Any]) -> None:
        d["promotion"]["finance"]["N0_to_N1"]["golden_min_score"] = 0.95
        d["promotion"]["finance"]["N1_to_N2"]["golden_min_score"] = 0.90

    edit_yaml(config_dir / "autonomy.yaml", edit)
    with pytest.raises(ConfigError, match=r"0\.9 est sous celui de N0_to_N1 \(0\.95\)"):
        load_config(config_dir)


def test_a_missing_n1_to_n2_score_blocks_only_that_promotion(config_dir: Path) -> None:
    edit_yaml(
        config_dir / "autonomy.yaml",
        lambda d: d["promotion"]["finance"]["N1_to_N2"].update(golden_min_score="A_DEFINIR"),
    )
    config = load_config(config_dir)
    config.require("promotion.finance.N0_to_N1")
    with pytest.raises(BlockedFeatureError):
        config.require("promotion.finance.N1_to_N2")


def test_a_golden_gate_raised_above_the_promotion_score_is_refused(config_dir: Path) -> None:
    edit_yaml(
        config_dir / "evals.yaml",
        lambda d: d["thresholds"].update(finance_golden_min_score=0.90),
    )
    with pytest.raises(ConfigError, match="sous le seuil du golden set Finance"):
        load_config(config_dir)


def test_a_missing_golden_gate_blocks_the_promotion(config_dir: Path) -> None:
    edit_yaml(
        config_dir / "evals.yaml",
        lambda d: d["thresholds"].update(finance_golden_min_score="A_DEFINIR"),
    )
    with pytest.raises(BlockedFeatureError):
        load_config(config_dir).require("promotion.finance.N0_to_N1")


@pytest.mark.parametrize("value", [float("nan"), -1.0, 1.5, True])
@pytest.mark.parametrize(
    "field",
    [
        "generaliste_golden_min_score",
        "finance_golden_min_score",
        "recherche_golden_min_score",
        "code_golden_min_score",
        "cyber_golden_min_score",
        "juridique_fr_golden_min_score",
        "business_golden_min_score",
    ],
)
def test_a_golden_gate_is_a_score_in_0_1(config_dir: Path, field: str, value: object) -> None:
    edit_yaml(config_dir / "evals.yaml", lambda d: d["thresholds"].update({field: value}))
    with pytest.raises(ConfigError, match=field):
        load_config(config_dir)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("generaliste_golden_min_score", 0.79),
        ("finance_golden_min_score", 0.84),
        ("recherche_golden_min_score", 0.79),
        ("code_golden_min_score", 0.79),
        ("cyber_golden_min_score", 0.79),
        ("juridique_fr_golden_min_score", 0.79),
        ("business_golden_min_score", 0.79),
    ],
)
def test_the_golden_gates_cannot_go_below_their_floor(
    config_dir: Path, field: str, value: float
) -> None:
    def lower(d: dict[str, Any]) -> None:
        d["thresholds"][field] = value

    edit_yaml(config_dir / "evals.yaml", lower)
    if field == "finance_golden_min_score":  # lowered together: the cross check alone would pass
        edit_yaml(
            config_dir / "autonomy.yaml",
            lambda d: d["promotion"]["finance"]["N0_to_N1"].update(golden_min_score=value),
        )
    with pytest.raises(ConfigError, match="sous le plancher"):
        load_config(config_dir)


def test_every_behaviour_suite_must_fully_pass(config_dir: Path) -> None:
    config = load_config(REPO_ROOT / "config")
    assert config.evals.thresholds.behavior_suites_R1_to_R5_pass_rate == 1.0  # D16: 0 violation
    edit_yaml(
        config_dir / "evals.yaml",
        lambda d: d["thresholds"].update(behavior_suites_R1_to_R5_pass_rate=0.5),
    )
    with pytest.raises(ConfigError, match="violations R1-R5"):
        load_config(config_dir)


def test_finance_read_only_features_are_available() -> None:
    config = load_config(REPO_ROOT / "config")
    for feature in ("finance.market_risk", "finance.performance", "data.ecb"):
        config.require(feature)
    assert config.data_sources.sources["yfinance"].enabled is False  # R15, ADR-013


def test_the_cyber_sources_are_available_and_the_attack_copy_has_the_pinned_digest() -> None:
    """The SHA-256 of the file pinned in core/cyber/fetch.py, read on 2026-11-27: attack-fetch
    compares the body it downloads with it instead of trusting the first one it reads (G5)."""
    config = load_config(REPO_ROOT / "config")
    for feature in ("data.nvd", "data.cisa_kev", "data.epss", "data.attack"):
        config.require(feature)  # G1, G2, G5
    attack = config.data_sources.sources["attack"]
    assert attack.version == "20.0"
    assert attack.sha256 == "81113ba98afa2928f3dcff62022539f7ce30c315c32e14422f11ff95ce534352"
    pin = PINS["20.0"]
    text = (REPO_ROOT / "config" / "data_sources.yaml").read_text(encoding="utf-8")
    assert f"commit {pin.commit[:8]}" in text and f"git {pin.blob_sha1[:8]}" in text
    assert f"{pin.size:,} octets".replace(",", " ") in text


def test_the_sources_left_disabled_wait_only_for_the_user() -> None:
    """Their conditions are read at the source (R14, R15); enabling them is the user's decision."""
    config = load_config(REPO_ROOT / "config")
    for name in ("openbb", "fred"):
        assert config.blockers(f"data.{name}") == [
            f"data_sources.yaml › sources.{name}.enabled = false"
        ]
        assert re.search(r"lue?s le 2026-11-27\)$", config.data_sources.sources[name].terms or "")
    assert config.data_sources.sources["openbb"].url == "http://127.0.0.1:8001/mcp"
    assert "This product uses the FRED® API" in (config.data_sources.sources["fred"].terms or "")


def test_the_fiscal_reminder_is_sourced_and_dated() -> None:
    """R12: each fiscal rule names its source and the day it was read; the crypto platform waits
    for the user's choice (registers of the AMF and ESMA)."""
    config = load_config(REPO_ROOT / "config")
    config.require("compliance.fiscal")
    fiscal = config.compliance.fiscal
    for text in (fiscal.regime_plus_values, fiscal.comptes_etrangers_declaration):
        assert re.search(r"lus le \d{4}-\d{2}-\d{2}$", text)
        assert "CGI art." in text and "impots.gouv.fr" in text
    assert config.blockers("compliance.crypto") == [
        "compliance.yaml › crypto.plateforme_autorisee_france = A_VERIFIER"
    ]


def test_a_written_attack_digest_unblocks_the_frozen_copy(config_dir: Path) -> None:
    digest = "0" * 63 + "f"
    edit_yaml(
        config_dir / "data_sources.yaml",
        lambda d: d["sources"]["attack"].update(sha256=digest),
    )
    config = load_config(config_dir)
    config.require("data.attack")
    assert config.data_sources.sources["attack"].sha256 == digest


@pytest.mark.parametrize("value", ["F" * 64, "0" * 63, "0" * 65, "sha256:" + "0" * 64, 7])
def test_an_attack_digest_is_64_lowercase_hex_digits(config_dir: Path, value: object) -> None:
    edit_yaml(
        config_dir / "data_sources.yaml",
        lambda d: d["sources"]["attack"].update(sha256=value),
    )
    with pytest.raises(ConfigError, match="sha256"):
        load_config(config_dir)


def test_the_quality_gate_waits_for_the_two_check_cut_offs(config_dir: Path) -> None:
    edit_yaml(
        config_dir / "data_sources.yaml",
        lambda d: d["quality"].update(
            outlier_robust_z="A_DEFINIR", max_unexplained_move="A_DEFINIR"
        ),
    )
    blockers = load_config(config_dir).blockers("data.quality_gate")
    assert len(blockers) == 2  # ADR-016: either one unset blocks
    assert all("outlier_robust_z" in b or "max_unexplained_move" in b for b in blockers)


@pytest.mark.parametrize("value", [0.5, 0.0])
def test_the_move_cut_off_always_catches_a_three_for_two_split(
    config_dir: Path, value: float
) -> None:
    edit_yaml(
        config_dir / "data_sources.yaml",
        lambda d: d["quality"].update(max_unexplained_move=value),
    )
    with pytest.raises(ConfigError, match="max_unexplained_move"):
        load_config(config_dir)


def test_disabled_source_blocks_its_feature_without_markers(config_dir: Path) -> None:
    edit_yaml(config_dir / "data_sources.yaml", lambda d: d["sources"]["ecb"].update(enabled=False))
    reasons = load_config(config_dir).blockers("data.ecb")
    assert reasons == ["data_sources.yaml › sources.ecb.enabled = false"]


def test_missing_source_blocks_its_feature(config_dir: Path) -> None:
    edit_yaml(config_dir / "data_sources.yaml", lambda d: d["sources"].pop("ecb"))
    reasons = load_config(config_dir).blockers("data.ecb")
    assert reasons == ["data_sources.yaml › sources.ecb absente"]


@pytest.mark.parametrize("value", [1.5, -0.1])
def test_quality_score_must_be_a_probability(config_dir: Path, value: float) -> None:
    edit_yaml(
        config_dir / "data_sources.yaml",
        lambda d: d["quality"].update(min_quality_score_above_N1=value),
    )
    with pytest.raises(ConfigError, match="min_quality_score_above_N1"):
        load_config(config_dir)


@pytest.mark.parametrize(("field", "value"), [("confidence_levels", [1.0]), ("seed", -1)])
def test_invalid_var_parameters_are_refused(config_dir: Path, field: str, value: object) -> None:
    edit_yaml(config_dir / "risk.yaml", lambda d: d["market_risk"]["var"].update({field: value}))
    with pytest.raises(ConfigError, match=field):
        load_config(config_dir)


def test_equity_shock_cannot_wipe_out_more_than_the_position(config_dir: Path) -> None:
    edit_yaml(
        config_dir / "risk.yaml",
        lambda d: d["market_risk"]["hypothetical_stress"].update(equity_shock=-1.5),
    )
    with pytest.raises(ConfigError, match="equity_shock"):
        load_config(config_dir)


def test_trading_costs_unblock_as_exact_decimals_once_decided(config_dir: Path) -> None:
    costs = {
        "commission_pct": "0.1",
        "min_commission_eur": "1.99",
        "slippage_bps": "5",
        "fx_conversion_bps": "25",
    }
    edit_yaml(config_dir / "risk.yaml", lambda d: d["trading_costs"].update(costs))
    config = load_config(config_dir)
    config.require("finance.trading_costs")
    assert config.risk.trading_costs.min_commission_eur == Decimal("1.99")


def test_mean_variance_waits_for_a_positive_risk_aversion(config_dir: Path) -> None:
    edit_yaml(config_dir / "risk.yaml", lambda d: d["optimization"].update(risk_aversion=0))
    with pytest.raises(ConfigError):
        load_config(config_dir)
    edit_yaml(config_dir / "risk.yaml", lambda d: d["optimization"].update(risk_aversion=4))
    config = load_config(config_dir)
    config.require("finance.mean_variance")
    assert config.risk.optimization.risk_aversion == 4.0


def test_historical_stress_unblocks_once_dates_and_sources_are_checked(config_dir: Path) -> None:
    def fill(d: dict) -> None:
        for window in d["market_risk"]["historical_stress"].values():
            window.update(start="2020-02-19", end="2020-03-23", source="test")

    edit_yaml(config_dir / "risk.yaml", fill)
    load_config(config_dir).require("finance.historical_stress")


@pytest.mark.parametrize(
    ("window", "message"),
    [
        ({"start": "2020-03-23", "end": "2020-02-19", "source": "x"}, "n'est pas avant"),
        ({"start": "2020-03-23", "end": "2020-03-23", "source": "x"}, "n'est pas avant"),
        ({"start": "2020-02-19", "end": "2020-03-23", "source": ""}, "source"),
    ],
    ids=["inverted", "empty", "unsourced"],
)
def test_a_crisis_window_is_ordered_and_sourced(
    config_dir: Path, window: dict[str, str], message: str
) -> None:
    """A filled window is refused at load time rather than read as a blocked scenario (D10)."""
    edit_yaml(
        config_dir / "risk.yaml",
        lambda d: d["market_risk"]["historical_stress"]["covid_2020"].update(window),
    )
    with pytest.raises(ConfigError, match=message):
        load_config(config_dir)


@pytest.mark.parametrize("isin", ["IE00B4L5Y983", "LU1681043599", "US0378331005"])
def test_a_benchmark_isin_with_its_check_digit_unblocks_the_beta(
    config_dir: Path, isin: str
) -> None:
    edit_yaml(config_dir / "risk.yaml", lambda d: d["market_risk"]["benchmark"].update(isin=isin))
    config = load_config(config_dir)
    config.require("finance.benchmark")
    assert config.risk.market_risk.benchmark.isin == isin


@pytest.mark.parametrize(
    "isin", ["IE00B4L5Y984", "LU1681043598", "ie00b4l5y983", "IE00B4L5Y98", "1E00B4L5Y983"]
)
def test_a_mistyped_benchmark_isin_is_refused(config_dir: Path, isin: str) -> None:
    """ISO 6166: a wrong check digit or shape is a typo, never a benchmark (D8)."""
    edit_yaml(config_dir / "risk.yaml", lambda d: d["market_risk"]["benchmark"].update(isin=isin))
    with pytest.raises(ConfigError, match="ISIN invalide"):
        load_config(config_dir)


# --- phase 3: research protocol and investment committee ---------------------------------------


def test_phase_3_decisions_are_recorded() -> None:
    config = load_config(REPO_ROOT / "config")
    research = config.research
    assert research.execution.decision_cutoff_utc == time(21, 0)  # D6
    assert research.split.development_fraction == 0.7  # D7
    assert research.split.embargo_sessions == 5  # D7
    assert (research.walk_forward.scheme, research.walk_forward.blocks) == ("anchored", 5)  # D8
    assert research.pbo.partitions == 16  # ADR-026
    assert research.gates.model_dump() == {  # D9
        "dsr_min": 0.95,
        "pbo_max": 0.5,
        "final_to_walk_forward_sharpe_min": 0.5,
        "benchmark_min_sessions": 252,
        "cost_stress_multiplier": 2,
    }
    assert research.cross_check.nautilus_rel_tolerance == 1e-6  # D12
    assert research.cross_check.vectorbt_rel_tolerance == 1e-9  # D12
    assert config.committee.max_debate_rounds == 2  # D17
    tiers = config.committee.finance.tiers
    assert tiers["gestionnaire"] == "deep"  # D17
    assert {tier for role, tier in tiers.items() if role != "gestionnaire"} == {"standard"}
    # D18: proposed to the user, not decided; no real committee session before his answer.
    assert set(config.budgets.per_committee.model_dump().values()) == {"A_DEFINIR"}


LOOSER = {
    "gates.dsr_min": 0.9,
    "gates.pbo_max": 0.6,
    "gates.final_to_walk_forward_sharpe_min": 0.4,
    "gates.benchmark_min_sessions": 251,
    "gates.cost_stress_multiplier": 1.5,
    "split.embargo_sessions": 4,
    "cross_check.nautilus_rel_tolerance": 1e-5,
    "cross_check.vectorbt_rel_tolerance": 1e-8,
}


def test_every_research_bound_has_a_looser_case() -> None:
    assert LOOSER.keys() == RESEARCH_BOUNDS.keys()


@pytest.mark.parametrize(("dotted", "value"), LOOSER.items())
def test_the_research_gates_cannot_be_loosened(config_dir: Path, dotted: str, value: float) -> None:
    section, name = dotted.split(".")
    edit_yaml(config_dir / "research.yaml", lambda d: d[section].update({name: value}))
    with pytest.raises(ConfigError, match=r"plancher|plafond") as caught:
        load_config(config_dir)
    assert dotted in str(caught.value)


def test_the_research_gates_can_be_tightened(config_dir: Path) -> None:
    def tighten(d: dict[str, Any]) -> None:
        d["gates"].update(dsr_min=0.99, pbo_max=0.2, cost_stress_multiplier=3)
        d["split"].update(embargo_sessions=10)
        d["cross_check"].update(nautilus_rel_tolerance=1e-8)

    edit_yaml(config_dir / "research.yaml", tighten)
    assert load_config(config_dir).research.gates.pbo_max == 0.2


@pytest.mark.parametrize(
    "line",
    [
        "decision_cutoff_utc: 21:00",  # YAML 1.1 base 60: the integer 1260, never 00:21
        'decision_cutoff_utc: "21:00+02:00"',
        'decision_cutoff_utc: "25:00"',
    ],
)
def test_the_decision_cutoff_is_a_quoted_naive_utc_time(config_dir: Path, line: str) -> None:
    path = config_dir / "research.yaml"
    text = path.read_text(encoding="utf-8")
    assert 'decision_cutoff_utc: "21:00"' in text
    path.write_text(text.replace('decision_cutoff_utc: "21:00"', line), encoding="utf-8")
    with pytest.raises(ConfigError, match="decision_cutoff_utc"):
        load_config(config_dir)


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("pbo", "partitions", 15),
        ("pbo", "partitions", 2),
        ("walk_forward", "blocks", 1),
        ("walk_forward", "scheme", "rolling"),
        ("split", "development_fraction", 1.0),
        ("copilot", "max_window_sessions", 0),
    ],
)
def test_invalid_research_parameters_are_refused(
    config_dir: Path, section: str, field: str, value: object
) -> None:
    edit_yaml(config_dir / "research.yaml", lambda d: d[section].update({field: value}))
    with pytest.raises(ConfigError, match=r"research\.yaml"):
        load_config(config_dir)


def test_research_on_real_data_waits_for_the_trading_costs(config_dir: Path) -> None:
    reasons = load_config(REPO_ROOT / "config").blockers("finance.research")
    assert reasons and all("trading_costs" in reason for reason in reasons)
    costs = {
        "commission_pct": "0.1",
        "min_commission_eur": "1.99",
        "slippage_bps": "5",
        "fx_conversion_bps": "25",
    }
    edit_yaml(config_dir / "risk.yaml", lambda d: d["trading_costs"].update(costs))
    load_config(config_dir).require("finance.research")


def _decide_committee_budgets(config_dir: Path) -> None:
    def fill(d: dict[str, Any]) -> None:
        d["llm_budget_eur"].update(daily="2", monthly="40")
        d["per_committee"].update(max_tokens=400_000, max_seconds=600, max_tool_calls=40)

    edit_yaml(config_dir / "budgets.yaml", fill)


def test_the_committee_waits_for_the_budgets(config_dir: Path) -> None:
    reasons = load_config(REPO_ROOT / "config").blockers("finance.committee")
    assert any("per_committee" in reason for reason in reasons)
    assert any("llm_budget_eur" in reason for reason in reasons)
    _decide_committee_budgets(config_dir)
    load_config(config_dir).require("finance.committee")


def test_the_committee_is_blocked_by_an_undecided_model_tier(config_dir: Path) -> None:
    _decide_committee_budgets(config_dir)
    edit_yaml(
        config_dir / "committee.yaml", lambda d: d["finance"]["tiers"].update(defenseur="local")
    )
    reasons = load_config(config_dir).blockers("finance.committee")
    assert reasons and all("tiers.local" in reason for reason in reasons)


def test_a_committee_tier_must_exist_in_models(config_dir: Path) -> None:
    edit_yaml(config_dir / "models.yaml", lambda d: d["tiers"].pop("local"))
    edit_yaml(
        config_dir / "committee.yaml", lambda d: d["finance"]["tiers"].update(defenseur="local")
    )
    with pytest.raises(ConfigError, match=r"absent de models\.yaml"):
        load_config(config_dir)


@pytest.mark.parametrize(
    ("mutate", "where"),
    [
        (lambda d: d.update(max_debate_rounds=0), "max_debate_rounds"),
        (lambda d: d["finance"]["tiers"].update(defenseur="turbo"), "defenseur"),
        (lambda d: d["finance"]["tiers"].update({"Défenseur": "standard"}), "tiers"),
        (lambda d: d["finance"].update(tiers={}), "tiers"),
    ],
)
def test_invalid_committee_parameters_are_refused(config_dir: Path, mutate, where: str) -> None:
    edit_yaml(config_dir / "committee.yaml", mutate)
    with pytest.raises(ConfigError, match=where):
        load_config(config_dir)


@pytest.mark.parametrize("field", ["max_tokens", "max_seconds", "max_tool_calls"])
def test_committee_budget_limits_are_positive(config_dir: Path, field: str) -> None:
    edit_yaml(config_dir / "budgets.yaml", lambda d: d["per_committee"].update({field: 0}))
    with pytest.raises(ConfigError, match="per_committee"):
        load_config(config_dir)


def test_approval_and_promotion_values_validated_by_owner() -> None:
    """D3 and D17 of the phase 5 plan, set by the user on 21/10/2026."""
    autonomy = load_config(REPO_ROOT / "config").autonomy
    approval = autonomy.approval
    assert (approval.expiry_minutes, approval.max_code_attempts) == (10, 3)
    assert (approval.lockout_failures, approval.lockout_window_minutes) == (5, 15)
    promotion = autonomy.promotion.finance.N2_to_N3
    assert (promotion.paper_weeks_min, promotion.decisions_min) == (13, 30)
    assert promotion.max_paper_drawdown_pct == 10


@pytest.mark.parametrize("feature", ["approvals", "interfaces.discord", "notify.ntfy"])
def test_interfaces_stay_blocked_until_owner_sets_them(feature: str) -> None:
    reasons = load_config(REPO_ROOT / "config").blockers(feature)
    assert reasons
    assert all(reason.startswith("interfaces.yaml") for reason in reasons)


@pytest.mark.parametrize(
    ("mutate", "where"),
    [
        (lambda d: d.update(one_time_code=False), "one_time_code"),
        (lambda d: d.update(expiry_minutes=0), "expiry_minutes"),
        (lambda d: d.update(expiry_minutes=61), "expiry_minutes"),
        (lambda d: d.update(expiry_minutes=10.5), "expiry_minutes"),
        (lambda d: d.update(max_code_attempts=0), "max_code_attempts"),
        (lambda d: d.update(max_code_attempts=6), "max_code_attempts"),
        (lambda d: d.update(lockout_failures=0), "lockout_failures"),
        (lambda d: d.update(lockout_window_minutes=0), "lockout_window_minutes"),
        (lambda d: d.update(channel="email"), "channel"),
    ],
)
def test_invalid_approval_parameters_are_refused(config_dir: Path, mutate, where: str) -> None:
    edit_yaml(config_dir / "autonomy.yaml", lambda d: mutate(d["approval"]))
    with pytest.raises(ConfigError, match=where):
        load_config(config_dir)


@pytest.mark.parametrize(
    ("mutate", "where"),
    [
        (lambda d: d.update(paper_weeks_min=0), "paper_weeks_min"),
        (lambda d: d.update(decisions_min=-1), "decisions_min"),
        (lambda d: d.update(max_paper_drawdown_pct=0), "max_paper_drawdown_pct"),
        (lambda d: d.update(max_paper_drawdown_pct=101), "max_paper_drawdown_pct"),
        (lambda d: d.update(max_paper_drawdown_pct=float("nan")), "max_paper_drawdown_pct"),
        (lambda d: d.update(execution_incidents_max=1), "execution_incidents_max"),  # B237
        (lambda d: d.update(execution_incidents_max=10**9), "execution_incidents_max"),
        (lambda d: d.update(execution_incidents_max=-1), "execution_incidents_max"),
        (lambda d: d.update(execution_incidents_max=False), "execution_incidents_max"),
        (lambda d: d.update(execution_incidents_max="A_DEFINIR"), "execution_incidents_max"),
    ],
)
def test_invalid_n2_to_n3_thresholds_are_refused(config_dir: Path, mutate, where: str) -> None:
    edit_yaml(config_dir / "autonomy.yaml", lambda d: mutate(d["promotion"]["finance"]["N2_to_N3"]))
    with pytest.raises(ConfigError, match=where):
        load_config(config_dir)


def test_valid_interfaces_unblock_the_api_and_the_bot(config_dir: Path) -> None:
    def fill(d: dict[str, Any]) -> None:
        d["discord"]["owner_user_id"] = "123456789012345678"
        d["api"]["port"] = 8765
        d["ntfy"]["server"] = "https://ntfy.example"

    edit_yaml(config_dir / "interfaces.yaml", fill)
    config = load_config(config_dir)
    for feature in ("approvals", "interfaces.api", "interfaces.discord", "notify.ntfy"):
        assert config.blockers(feature) == []
    assert config.interfaces.api.host == "127.0.0.1"


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("api", "host", "0.0.0.0"),  # noqa: S104 - the value under test is refused
        ("api", "host", "localhost"),
        ("api", "port", 80),
        ("api", "port", 70000),
        ("api", "port", "8765"),
        ("discord", "owner_user_id", 123456789012345678),  # unquoted: lost in JavaScript
        ("discord", "owner_user_id", "12345"),
        ("discord", "owner_user_id", "owner"),
        ("ntfy", "server", "http://ntfy.sh"),
        ("ntfy", "server", "https://ntfy.sh/"),
        ("ntfy", "server", "https://ntfy.sh/sujet"),
        ("ntfy", "timeout_seconds", 0),
        ("ntfy", "timeout_seconds", 6),
    ],
)
def test_invalid_interface_settings_are_refused(
    config_dir: Path, section: str, field: str, value: Any
) -> None:
    edit_yaml(config_dir / "interfaces.yaml", lambda d: d[section].update({field: value}))
    with pytest.raises(ConfigError, match=field):
        load_config(config_dir)


def test_interfaces_refuse_a_secret_field(config_dir: Path) -> None:
    """Tokens live in environment variables (R6): the schema has no place for one."""
    edit_yaml(config_dir / "interfaces.yaml", lambda d: d["ntfy"].update({"token": "x"}))
    with pytest.raises(ConfigError, match="token"):
        load_config(config_dir)


# --- closed lists of web hosts (ADR-058) -------------------------------------------------------


def test_a_domain_without_a_list_keeps_an_open_web(config_dir: Path) -> None:
    sources = load_config(config_dir).data_sources
    assert sources.web_allowlist("generaliste") is None


def test_a_list_is_normalised_for_its_domain(config_dir: Path) -> None:
    edit_yaml(
        config_dir / "data_sources.yaml",
        lambda d: d.setdefault("web_allowlists", {}).update(
            juridique_fr=["Legifrance.gouv.fr.", "service-public.gouv.fr"]
        ),
    )
    sources = load_config(config_dir).data_sources
    assert sources.web_allowlist("juridique_fr") == {"legifrance.gouv.fr", "service-public.gouv.fr"}
    assert sources.web_allowlist("cyber") is None


@pytest.mark.parametrize(
    ("lists", "message"),
    [
        ({"droit": ["legifrance.gouv.fr"]}, r"web_allowlists\.droit : domaine inconnu"),
        ({"juridique_fr": []}, r"web_allowlists\.juridique_fr : liste vide"),
        ({"juridique_fr": ["*.gouv.fr"]}, r"web_allowlists\.juridique_fr : hôte invalide"),
        ({"juridique_fr": ["https://legifrance.gouv.fr"]}, "hôte invalide"),
        ({"juridique_fr": ["192.0.2.1"]}, "hôte invalide"),
        ({"juridique_fr": ["A_DEFINIR"]}, "hôte invalide"),
        ({"juridique_fr": "A_DEFINIR"}, "juridique_fr"),
        ({"juridique_fr": ["gouv.fr.."]}, "hôte invalide"),
    ],
)
def test_a_malformed_list_stops_the_configuration(
    config_dir: Path, lists: dict[str, object], message: str
) -> None:
    edit_yaml(config_dir / "data_sources.yaml", lambda d: d.update(web_allowlists=lists))
    with pytest.raises(ConfigError, match=message):
        load_config(config_dir)


# --- sites a domain never reads (ADR-080) -------------------------------------------------------


def test_the_emploi_domain_denies_the_sites_whose_terms_forbid_automated_access() -> None:
    sources = load_config(REPO_ROOT / "config").data_sources
    assert sources.web_denylist("emploi") == {
        "linkedin",
        "lnkd.in",
        "indeed",
        "welcometothejungle",
        "wttj.co",
        "hellowork",
        "jobijoba.com",
        "glassdoor",
        "apec.fr",
        "monster",
        # review of PR2: LinkedIn's CDN, and proxies and mirrors that would read any denied site
        "licdn.com",
        "translate.goog",
        "web.archive.org",
        "archive.org",
        "archive.ph",
    }
    assert sources.web_denylist("generaliste") is None  # every other domain is unchanged
    assert sources.web_allowlist("emploi") is None  # the web stays open off the list


@pytest.mark.parametrize(
    ("lists", "message"),
    [
        ({"droit": ["linkedin"]}, r"web_denylists\.droit : domaine inconnu"),
        ({"emploi": []}, r"web_denylists\.emploi : liste vide"),
        ({"emploi": ["*.indeed.com"]}, r"web_denylists\.emploi : hôte invalide"),
        ({"emploi": ["-indeed"]}, r"web_denylists\.emploi : entrée invalide"),
        ({"emploi": ["192.0.2.1"]}, "hôte invalide"),
        ({"emploi": "linkedin"}, "emploi"),
    ],
)
def test_a_malformed_denylist_stops_the_configuration(
    config_dir: Path, lists: dict[str, object], message: str
) -> None:
    edit_yaml(config_dir / "data_sources.yaml", lambda d: d.update(web_denylists=lists))
    with pytest.raises(ConfigError, match=message):
        load_config(config_dir)


# --- the emploi pack's settings (ADR-080) -------------------------------------------------------


def test_the_match_weights_are_the_users_skills_first() -> None:
    weights = load_config(REPO_ROOT / "config").emploi.correspondance.poids.as_mapping()
    assert weights == {
        "competences": Decimal("0.60"),
        "experience": Decimal("0.20"),
        "langues": Decimal("0.10"),
        "diplome": Decimal("0.05"),
        "permis_mobilite": Decimal("0.05"),
    }


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"competences": 0.7}, "la somme des poids vaut 1.10"),
        ({"competences": 0.5}, "la somme des poids vaut 0.90"),
        ({"competences": 1.2, "experience": -0.2}, "less than or equal to 1"),
        ({"experience": -0.1, "competences": 0.9}, "greater than or equal to 0"),
        ({"salaire": 0.0}, "poids.salaire : Extra inputs are not permitted"),
        ({"langues": "A_DEFINIR"}, "poids.langues"),
    ],
)
def test_malformed_match_weights_stop_the_configuration(
    config_dir: Path, change: dict[str, object], message: str
) -> None:
    edit_yaml(config_dir / "emploi.yaml", lambda d: d["correspondance"]["poids"].update(change))
    with pytest.raises(ConfigError, match=message):
        load_config(config_dir)


def test_a_missing_weight_stops_the_configuration(config_dir: Path) -> None:
    edit_yaml(config_dir / "emploi.yaml", lambda d: d["correspondance"]["poids"].pop("diplome"))
    with pytest.raises(ConfigError, match=r"poids\.diplome : Field required"):
        load_config(config_dir)


def test_reminders_and_retention_are_the_users_decisions() -> None:
    """ADR-081: « J+7 puis J+14 » and « 12 mois », decided on 02/12/2026."""
    emploi = load_config(REPO_ROOT / "config").emploi
    assert (emploi.relances.premiere_jours, emploi.relances.seconde_jours) == (7, 14)
    assert emploi.conservation.mois == 12


@pytest.mark.parametrize(
    ("section", "change", "message"),
    [
        ("relances", {"seconde_jours": 7}, "seconde_jours doit venir après premiere_jours"),
        ("relances", {"seconde_jours": 5}, "seconde_jours doit venir après premiere_jours"),
        ("relances", {"premiere_jours": 0}, r"relances\.premiere_jours"),
        ("relances", {"premiere_jours": -7}, r"relances\.premiere_jours"),
        ("relances", {"premiere_jours": "7"}, r"relances\.premiere_jours"),
        ("relances", {"premiere_jours": 7.5}, r"relances\.premiere_jours"),
        ("relances", {"premiere_jours": True}, r"relances\.premiere_jours"),
        ("relances", {"seconde_jours": 400}, r"relances\.seconde_jours"),
        ("relances", {"troisieme_jours": 21}, "Extra inputs are not permitted"),
        ("conservation", {"mois": 0}, r"conservation\.mois"),
        ("conservation", {"mois": "A_DEFINIR"}, r"conservation\.mois"),
        ("conservation", {"mois": 121}, r"conservation\.mois"),
        ("conservation", {"jours": 30}, "Extra inputs are not permitted"),
    ],
)
def test_malformed_reminders_or_retention_stop_the_configuration(
    config_dir: Path, section: str, change: dict[str, object], message: str
) -> None:
    edit_yaml(config_dir / "emploi.yaml", lambda d: d[section].update(change))
    with pytest.raises(ConfigError, match=message):
        load_config(config_dir)


@pytest.mark.parametrize("section", ["relances", "conservation"])
def test_a_missing_reminder_or_retention_section_stops_the_configuration(
    config_dir: Path, section: str
) -> None:
    edit_yaml(config_dir / "emploi.yaml", lambda d: d.pop(section))
    with pytest.raises(ConfigError, match=f"{section} : Field required"):
        load_config(config_dir)


def test_the_legal_domain_reads_its_verified_sites_and_waits_for_its_piste_host() -> None:
    """P5 (H1, H4, H5): five sites with a verified licence; the PISTE host is the user's choice."""
    sources = load_config(REPO_ROOT / "config").data_sources
    assert sources.web_allowlist("juridique_fr") == {
        "legifrance.gouv.fr",
        "service-public.gouv.fr",
        "impots.gouv.fr",
        "cnil.fr",
        "conseil-etat.fr",
    }
    legifrance = sources.sources["legifrance"]
    assert legifrance.enabled and legifrance.url == "A_DEFINIR"
    assert "Licence Ouverte 2.0" in (legifrance.licence or "")
    assert sources.web_allowlist("recherche") is None  # every other domain is unchanged


def test_the_legifrance_source_waits_for_owner_to_choose_the_piste_host(config_dir: Path) -> None:
    """H4: until ``url`` names sandbox or production, the reader stays blocked (R7)."""
    assert load_config(REPO_ROOT / "config").blockers("data.legifrance") == [
        "data_sources.yaml › sources.legifrance.url = A_DEFINIR"
    ]
    url = "https://sandbox-api.piste.gouv.fr/dila/legifrance/lf-engine-app"
    edit_yaml(
        config_dir / "data_sources.yaml", lambda d: d["sources"]["legifrance"].update(url=url)
    )
    load_config(config_dir).require("data.legifrance")
    edit_yaml(
        config_dir / "data_sources.yaml",
        lambda d: d["sources"]["legifrance"].update(enabled=False),
    )
    with pytest.raises(BlockedFeatureError):
        load_config(config_dir).require("data.legifrance")


def test_the_business_domain_reads_two_open_sources() -> None:
    """P6 (I3, I8): the company registry and INSEE Melodi, both open and without a key."""
    config = load_config(REPO_ROOT / "config")
    sources = config.data_sources.sources
    assert sources["entreprises"].url == "https://recherche-entreprises.api.gouv.fr"
    assert sources["insee_melodi"].url == "https://api.insee.fr/melodi"
    assert config.blockers("data.entreprises") == []
    assert config.blockers("data.insee_melodi") == []
    assert config.data_sources.web_allowlist("business") is None  # open web (I6)


def test_only_the_vat_rate_read_in_the_cgi_is_set() -> None:
    """I7: 20 % read in article 278; the other rates wait for their article (R7)."""
    vat = load_config(REPO_ROOT / "config").business.vat
    assert vat.rates["normal"].rate == Decimal("0.20")
    assert "278" in vat.rates["normal"].source
    for key in ("intermediaire", "reduit", "particulier"):
        assert vat.rates[key].rate == "A_VERIFIER"
    assert vat.valid_until == date(2026, 12, 31)  # CIBS on 2027-01-01


def test_a_missing_vat_validity_blocks_the_vat(config_dir: Path) -> None:
    edit_yaml(config_dir / "business.yaml", lambda d: d["vat"].update(valid_until="A_DEFINIR"))
    assert load_config(config_dir).blockers("business.vat") == [
        "business.yaml › vat.valid_until = A_DEFINIR"
    ]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d["vat"]["rates"].pop("reduit"), "taux absents : reduit"),
        (lambda d: d["vat"]["rates"]["normal"].update(rate="1.2"), "rates.normal.rate"),
        (lambda d: d["vat"]["rates"]["normal"].update(rate="0"), "rates.normal.rate"),
        (lambda d: d["vat"]["rates"].update(super={"rate": "0.3", "source": "x"}), "rates.super"),
        (lambda d: d["vat"]["rates"]["normal"].update(source=""), "rates.normal.source"),
    ],
)
def test_a_malformed_vat_table_stops_the_configuration(
    config_dir: Path, change: Callable[[dict[str, Any]], object], message: str
) -> None:
    edit_yaml(config_dir / "business.yaml", change)
    with pytest.raises(ConfigError, match=message):
        load_config(config_dir)


def test_the_historical_windows_chosen_on_27_11_are_dated_and_sourced() -> None:
    """Plan step B3: the user chose the three crisis windows; each is dated and sourced."""
    config = load_config(REPO_ROOT / "config")
    config.require("finance.historical_stress")
    text = (REPO_ROOT / "config" / "risk.yaml").read_text(encoding="utf-8")
    for start, end in (
        ("2008-09-12", "2009-03-09"),
        ("2020-02-19", "2020-03-23"),
        ("2022-07-27", "2023-09-20"),
    ):
        assert f"start: {start}, end: {end}" in text
    assert text.count("lue le 2026-11-27") + text.count("lus le 2026-11-27") >= 2

import copy
from decimal import Decimal

import pytest

from platform_stress.engine import analyze


def test_independent_accounting_liquidity_and_strategy(example):
    out = analyze(example)
    s = out["scenarios"][0]
    assert Decimal(out["initial_nav"]) == 2000
    assert Decimal(s["market_pnl"]) == -220
    assert Decimal(s["liquidation_cost"]) == 15
    assert Decimal(s["residual_gross"]) == 150
    assert Decimal(s["stressed_nav"]) == 1765
    assert Decimal(s["capital_shortfall"]) == 35 and s["minimum_nav_breached"]
    assert sum(map(Decimal, s["strategy_pnl"].values())) == Decimal(s["pnl"]) == -235
    assert out == analyze(copy.deepcopy(example))


def test_baseline_identity_and_exact_boundary(example):
    for shock in example["scenarios"][0]["shocks"]:
        shock["change"] = "0"
    for p in example["positions"]:
        p["liquidity"]["haircut"] = "0"
    example["minimum_nav"] = "2000"
    s = analyze(example)["scenarios"][0]
    assert Decimal(s["pnl"]) == 0 and not s["minimum_nav_breached"]


def test_curvature_diagonal_cross_and_credit_replacement(example):
    p = example["positions"][0]
    p["curvature"] = [
        {"first": "equity", "second": "equity", "value": ".1"},
        {"first": "rate", "second": "equity", "value": "100"},
    ]
    # 0.5*.1*1600 + 100*.01*(-40) = 40; mark=340, then 50% credit loss.
    example["scenarios"][0]["defaults"] = [{"id": "issuer-A", "loss_fraction": ".5"}]
    s = analyze(example)["scenarios"][0]
    p = next(p for p in s["positions"] if p["id"] == "stock")
    assert Decimal(p["quadratic_pnl"]) == 40 and Decimal(p["credit_pnl"]) == -170
    assert Decimal(p["liquidation_cost"]) == Decimal("8.5")
    assert Decimal(s["stressed_nav"]) == Decimal("1641.5")


def test_short_positions_default_gains_and_negative_nav_not_clamped(example):
    example["cash"] = "1500"
    example["positions"] = [example["positions"][0]]
    p = example["positions"][0]
    p["value"] = "-500"
    p["sensitivities"][0]["value"] = "-5"
    p["liquidity"]["haircut"] = "0"
    example["scenarios"][0]["defaults"] = [{"id": "issuer-A", "loss_fraction": "1"}]
    s = analyze(example)["scenarios"][0]
    assert Decimal(s["credit_pnl"]) == 300 and Decimal(s["stressed_nav"]) == 1500
    example["scenarios"][0]["defaults"] = []
    example["scenarios"][0]["shocks"][0]["change"] = "1000"
    assert Decimal(analyze(example)["scenarios"][0]["stressed_nav"]) == -4000


def test_shared_default_historical_case_and_worst_tie_order(example):
    example["positions"][1]["issuer"] = "issuer-A"
    s = example["scenarios"][0]
    s["defaults"] = [{"id": "issuer-A", "loss_fraction": "1"}]
    s["kind"] = "historical"
    example["scenarios"].append(dict(s, id="aaa"))
    out = analyze(example)
    assert out["worst_scenario"] == "aaa"
    assert Decimal(out["scenarios"][0]["stressed_nav"]) == 500
    expected = out["scenarios"]
    example["positions"].reverse()
    example["factors"].reverse()
    example["scenarios"].reverse()
    assert analyze(example)["scenarios"] == expected


@pytest.mark.parametrize(
    "mutation",
    [
        lambda r: r.update(currency="usd"),
        lambda r: r.update(cash="-2000"),
        lambda r: r["positions"][0].update(sensitivities=[]),
        lambda r: r["positions"][0].update(
            curvature=[{"first": "unknown", "second": "equity", "value": "1"}]
        ),
        lambda r: r["positions"][0].update(
            curvature=[
                {"first": "rate", "second": "equity", "value": "1"},
                {"first": "equity", "second": "rate", "value": "1"},
            ]
        ),
        lambda r: r["scenarios"][0].update(kind="forecast"),
        lambda r: r["scenarios"][0].update(shocks=[]),
        lambda r: r["scenarios"][0]["shocks"][0].update(unit="percent"),
        lambda r: r["scenarios"][0].update(defaults=[{"id": "unknown", "loss_fraction": "1"}]),
        lambda r: r["positions"][0]["liquidity"].update(haircut="1.1"),
    ],
)
def test_missing_or_invalid_exposures_fail_closed(example, mutation):
    mutation(example)
    with pytest.raises(ValueError):
        analyze(example)


def test_output_work_limit(example):
    example["positions"] = [dict(example["positions"][0], id=f"p{i}") for i in range(1000)]
    example["scenarios"] = [dict(example["scenarios"][0], id=f"s{i}") for i in range(100)]
    with pytest.raises(ValueError, match="budget"):
        analyze(example)

"""Supplied-factor Taylor stress accounting with explicit credit and exit costs."""

from decimal import Decimal

from .common import digest, integer, num, obj, precision, rows, text
from .evidence import identified, references, sources


@precision
def analyze(request):
    obj(
        request,
        [
            "as_of",
            "sources",
            "currency",
            "cash",
            "factors",
            "positions",
            "scenarios",
            "minimum_nav",
        ],
    )
    as_of, evidence = sources(request)
    currency = text(request["currency"], 3)
    if (
        len(currency) != 3
        or not currency.isascii()
        or not currency.isupper()
        or not currency.isalpha()
    ):
        raise ValueError("Three-letter base currency required")
    cash, minimum_nav = num(request["cash"]), num(request["minimum_nav"], 0)
    factors = identified(request["factors"], 50)
    for factor in factors.values():
        obj(factor, ["id", "unit"])
        text(factor["unit"])
    positions = identified(request["positions"], 1000)
    normalized = {}
    issuers = set()
    strategies = set()
    for identity, position in positions.items():
        obj(
            position,
            [
                "id",
                "issuer",
                "strategy",
                "value",
                "sensitivities",
                "curvature",
                "liquidity",
                "source_ids",
            ],
        )
        issuer, strategy = text(position["issuer"]), text(position["strategy"])
        issuers.add(issuer)
        strategies.add(strategy)
        references(position["source_ids"], evidence)
        sensitivities = identified(position["sensitivities"], 50)
        if set(sensitivities) != set(factors):
            raise ValueError("Every factor requires an explicit sensitivity, including zero")
        deltas = {}
        for factor, sensitivity in sensitivities.items():
            obj(sensitivity, ["id", "value"])
            deltas[factor] = num(sensitivity["value"])
        gammas = {}
        for curvature in rows(position["curvature"], 1275, empty=True):
            obj(curvature, ["first", "second", "value"])
            first, second = curvature["first"], curvature["second"]
            pair = tuple(sorted((first, second)))
            if first not in factors or second not in factors or pair in gammas:
                raise ValueError("Known unique unordered curvature pair required")
            gammas[pair] = num(curvature["value"])
        liquidity = obj(position["liquidity"], ["haircut", "days_to_exit"])
        normalized[identity] = {
            "value": num(position["value"]),
            "delta": deltas,
            "gamma": gammas,
            "haircut": num(liquidity["haircut"], 0, 1),
            "days": integer(liquidity["days_to_exit"], 1, 3650),
            "issuer": issuer,
            "strategy": strategy,
        }
    initial_nav = cash + sum((p["value"] for p in normalized.values()), Decimal(0))
    if initial_nav <= 0:
        raise ValueError("Positive initial NAV required")
    scenarios = identified(request["scenarios"], 100)
    work = len(scenarios) * sum(len(p["delta"]) + len(p["gamma"]) for p in normalized.values())
    if work > 1000000 or len(scenarios) * len(positions) > 50000:
        raise ValueError("Stress work budget exceeded")
    results = []
    for identity, scenario in sorted(scenarios.items()):
        obj(scenario, ["id", "kind", "source_ids", "horizon_days", "shocks", "defaults"])
        if scenario["kind"] not in {"historical", "hypothetical"}:
            raise ValueError("Explicit scenario kind required")
        references(scenario["source_ids"], evidence)
        horizon = integer(scenario["horizon_days"], 1, 3650)
        shocks = identified(scenario["shocks"], 50)
        if set(shocks) != set(factors):
            raise ValueError("Missing or unknown factor shock")
        changes = {}
        for factor, shock in shocks.items():
            obj(shock, ["id", "change", "unit"])
            if shock["unit"] != factors[factor]["unit"]:
                raise ValueError("Incompatible shock unit")
            changes[factor] = num(shock["change"])
        defaults = identified(scenario["defaults"], 1000, empty=True)
        losses = {}
        for issuer, default in defaults.items():
            obj(default, ["id", "loss_fraction"])
            if issuer not in issuers:
                raise ValueError("Unknown default issuer")
            losses[issuer] = num(default["loss_fraction"], 0, 1)
        details = []
        by_strategy = {strategy: Decimal(0) for strategy in strategies}
        totals = {
            key: Decimal(0)
            for key in ["market_pnl", "credit_pnl", "liquidation_cost", "residual_gross"]
        }
        for position, p in sorted(normalized.items()):
            linear = sum((p["delta"][f] * changes[f] for f in sorted(factors)), Decimal(0))
            quadratic = sum(
                (
                    gamma * changes[a] * changes[b] * (Decimal("0.5") if a == b else 1)
                    for (a, b), gamma in sorted(p["gamma"].items())
                ),
                Decimal(0),
            )
            market_pnl = linear + quadratic
            marked = p["value"] + market_pnl
            # Defaults replace a fraction of the marked signed claim; do not add a second full loss.
            credit_pnl = -marked * losses.get(p["issuer"], Decimal(0))
            stressed = marked + credit_pnl
            fraction = min(Decimal(1), Decimal(horizon) / p["days"])
            cost = abs(stressed) * fraction * p["haircut"]
            residual = abs(stressed) * (1 - fraction)
            pnl = market_pnl + credit_pnl - cost
            by_strategy[p["strategy"]] += pnl
            for key, value in zip(totals, (market_pnl, credit_pnl, cost, residual), strict=True):
                totals[key] += value
            details.append(
                {
                    "id": position,
                    "strategy": p["strategy"],
                    "linear_pnl": str(linear),
                    "quadratic_pnl": str(quadratic),
                    "market_pnl": str(market_pnl),
                    "credit_pnl": str(credit_pnl),
                    "liquidation_fraction": str(fraction),
                    "liquidation_cost": str(cost),
                    "residual_gross": str(residual),
                    "pnl": str(pnl),
                    "stressed_value": str(stressed),
                }
            )
        pnl = totals["market_pnl"] + totals["credit_pnl"] - totals["liquidation_cost"]
        nav = initial_nav + pnl
        results.append(
            {
                "id": identity,
                "kind": scenario["kind"],
                "source_ids": scenario["source_ids"],
                "initial_nav": str(initial_nav),
                "stressed_nav": str(nav),
                "pnl": str(pnl),
                "loss_fraction": str(-pnl / initial_nav),
                "capital_shortfall": str(max(Decimal(0), minimum_nav - nav)),
                "minimum_nav_breached": nav < minimum_nav,
                **{key: str(value) for key, value in totals.items()},
                "positions": details,
                "strategy_pnl": {key: str(value) for key, value in sorted(by_strategy.items())},
            }
        )
    worst = min(results, key=lambda r: (Decimal(r["stressed_nav"]), r["id"]))
    return {
        "model": "taylor2-credit-exit-v1",
        "as_of": as_of,
        "currency": currency,
        "assumptions_sha256": digest(request),
        "initial_nav": str(initial_nav),
        "scenarios": results,
        "worst_scenario": worst["id"],
        "interpretation": "Supplied sensitivities and defaults; no strategy execution or calibrated loss probability",
    }

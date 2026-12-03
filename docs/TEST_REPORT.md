# Local v0.1 verification — 2026-12-03

Tested source: `5401739b7213c5db212ed7527e2ab8ac0c37af67`. Later evidence/CI-only commits do not change runtime, tests, scripts or dependencies. [Acceptance gate](ACCEPTANCE.md) and [specification](SPECIFICATION.md) define this release. Original fixtures are synthetic.

| Check | Observed result |
| --- | --- |
| Unit/contract tests | 20 passed |
| Statement coverage | 99.02% (required ≥90%) |
| Locked lint/format | Passed |
| Actual installed CLI smoke | Passed; known results, exact reproduction, redacted invalid input |
| Benchmark | 100 stateless example analyses in 4.864 ms / 15,000 ms predeclared budget |
| Resolved dependency audit | No known vulnerabilities reported at verification time |
| Wheel/source build | Passed; MIT license expression/file and owner metadata verified |

```sh
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run pytest -q --cov=platform_stress --cov-report=term-missing --cov-fail-under=90
uv run python scripts/smoke.py
uv run python scripts/benchmark.py
uv run pip-audit --skip-editable --format json
uv build
```

Raw evidence: [tests](test-results.txt), [CLI smoke](smoke-results.txt), [benchmark/environment](benchmark.json), [audit JSON](dependency-audit.json), [audit output](dependency-audit-results.txt), [build](build-results.txt), [lint](lint-results.txt), [format](format-results.txt). Local tests ran on the Python version recorded in the benchmark. GitHub Actions repeats the locked gate on Python 3.12 and 3.13; successful exact-commit CI is separately recorded in the private registry upon completion.

Evidence validates the supplied numerical contracts, knowledge gates and rejection behavior. Statement coverage is not branch coverage or economic/model validation. Source timestamps/completeness/coefficients are operator assertions. Decimal arithmetic is rounded to the declared 60-digit context when necessary. Audits do not exclude unknown vulnerabilities. No external dataset/model calibration, regulatory certification, live trading or production deployment is claimed.

# physics-verifier-harness

[![CI](https://github.com/ravi-evals/physics-verifier-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/ravi-evals/physics-verifier-harness/actions/workflows/ci.yml)
![Python 3.13](https://img.shields.io/badge/Python-3.13-blue.svg)
![Pytest](https://img.shields.io/badge/tested%20with-pytest-green.svg)

A deterministic **Physics/STEM verification harness and multi-topic mini-benchmark** built with **SymPy**, **Pint**, and **Pydantic v2**. It grades LLM answers without naive string matching, LLM-as-a-judge, or paid API calls.

## Architecture

```text
LLM Saved JSON Output (Replay Mode)
        │
        ▼
  src/parser.py          Safe AST allow-list parser (zero raw eval())
        │                + LaTeX/unit normalization + lambda -> lam
        ▼
  src/verifier.py        Pint dimensional analysis & unit conversion
        │                + SymPy symbolic equivalence & deterministic numeric fallback
        ▼
  Error Taxonomy         9 categories: unit_conversion_error, dimensional_error,
                         sign_error, tolerance_error, value_mismatch,
                         algebra_mismatch, symbol_mismatch, unit_parse_error, format_error
        │
        ▼
  src/runner.py  ──────► reports/results.json (pass@1 overall & by topic)
  src/report.py  ──────► reports/summary.md + reports/figures/*.png (Matplotlib Agg)
  src/audit.py   ──────► reports/audit_summary.json (FP/FN verifier audit)
```

## Benchmark Overview

- **45 curated physics tasks** across 5 topics (9 tasks each): Classical Mechanics, Electromagnetism, Thermodynamics, Optics, and Modern Physics.
- **Intentional LLM traps:** `g` vs `kg`, `cm` vs `m`, `mA` vs `A`, `°C` vs `K`, `eV` vs `J`, sign conventions, `g=9.8` vs `9.81`, and equivalent symbolic expressions.
- **Replay-mode evaluation:** Uses saved JSON prediction files in `data/model_outputs/` for zero-cost reproducibility.

## Replay Results (45 Tasks)

| Model (Simulated Replay) | Passed | Total | pass@1 |
|---|---:|---:|---:|
| `frontier_model_sim` | 42 | 45 | 93.3% |
| `mid_tier_model_sim` | 33 | 45 | 73.3% |
| `small_model_sim` | 16 | 45 | 35.6% |

### Verifier Audit (32 Hand-Labeled Cases)

| Metric | Value |
|---|---|
| Total cases | 32 |
| TP / TN | 21 / 11 |
| FP / FN | 0 / 0 |
| Accuracy | 100.00% |
| False Positive Rate (FPR) | 0.00% |
| False Negative Rate (FNR) | 0.00% |

## Visualizations

![Overall pass@1](reports/figures/pass_at_1_overall.png)
![pass@1 by Topic](reports/figures/pass_at_1_by_topic.png)
![Error Breakdown](reports/figures/error_breakdown.png)

## Reproduce Locally

### Windows PowerShell

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

python -m pytest -v
python -m src.audit
python -m src.runner
python -m src.report
```

### Docker (Optional)

```powershell
docker build -t physics-verifier-harness .
docker run --rm physics-verifier-harness
```

## Limitations & Future Work

- Model outputs in `data/model_outputs/` are curated replay fixtures (`*_sim.json`) rather than live API traces; real outputs can be dropped in using the same `{task_id, raw_output}` JSON schema.
- The parser handles standard algebraic expressions and common LaTeX wrappers (`\frac`, `\sqrt`, `\pi`, `\lambda`) rather than full multi-step LaTeX proof trees.
- The hand-labeled audit set (32 cases) is a focused sanity check and can be expanded to cover rarer edge cases such as complex numbers or implicit units.
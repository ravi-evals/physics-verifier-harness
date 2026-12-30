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
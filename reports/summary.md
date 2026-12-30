# Benchmark Evaluation Summary

**Total tasks:** 45

## Overall pass@1

| Model | Passed | Total | pass@1 |
|---|---:|---:|---:|
| `frontier_model_sim` | 42 | 45 | 93.3% |
| `mid_tier_model_sim` | 33 | 45 | 73.3% |
| `small_model_sim` | 16 | 45 | 35.6% |

## pass@1 by Topic

| Topic | `frontier_model_sim` | `mid_tier_model_sim` | `small_model_sim` |
|---|---:|---:|---:|
| Classical Mechanics | 100.0% | 55.6% | 22.2% |
| Electromagnetism | 100.0% | 77.8% | 33.3% |
| Modern Physics | 88.9% | 88.9% | 44.4% |
| Optics | 77.8% | 77.8% | 44.4% |
| Thermodynamics | 100.0% | 66.7% | 33.3% |

## Error Breakdown by Category

| Error Category | `frontier_model_sim` | `mid_tier_model_sim` | `small_model_sim` | Total |
|---|---:|---:|---:|---:|
| `unit_conversion_error` | 0 | 4 | 5 | 9 |
| `dimensional_error` | 0 | 0 | 2 | 2 |
| `sign_error` | 3 | 3 | 7 | 13 |
| `tolerance_error` | 0 | 1 | 1 | 2 |
| `value_mismatch` | 0 | 2 | 6 | 8 |
| `algebra_mismatch` | 0 | 1 | 4 | 5 |
| `symbol_mismatch` | 0 | 1 | 1 | 2 |
| `unit_parse_error` | 0 | 0 | 2 | 2 |
| `format_error` | 0 | 0 | 1 | 1 |

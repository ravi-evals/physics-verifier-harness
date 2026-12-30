from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.schema import BenchmarkTask
from src.verifier import verify_answer

DEFAULT_TASKS_PATH = Path("data/benchmark_tasks.json")
DEFAULT_AUDIT_PATH = Path("data/audit_labels.json")
DEFAULT_OUTPUT_PATH = Path("reports/audit_summary.json")


def run_audit(
    tasks_path: Path = DEFAULT_TASKS_PATH,
    audit_path: Path = DEFAULT_AUDIT_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
) -> dict[str, Any]:
    tasks_raw = json.loads(tasks_path.read_text(encoding="utf-8"))
    tasks = {t["task_id"]: BenchmarkTask.model_validate(t) for t in tasks_raw}

    audit_cases = json.loads(audit_path.read_text(encoding="utf-8"))

    tp = tn = fp = fn = 0
    mismatches: list[dict[str, Any]] = []

    for case in audit_cases:
        task = tasks[case["task_id"]]
        res = verify_answer(task, case["raw_output"])
        pred = res.passed
        truth = bool(case["human_label"])

        if pred and truth:
            tp += 1
        elif not pred and not truth:
            tn += 1
        elif pred and not truth:
            fp += 1
            mismatches.append(
                {
                    "audit_id": case["audit_id"],
                    "task_id": case["task_id"],
                    "type": "false_positive",
                    "raw_output": case["raw_output"],
                    "details": res.details,
                }
            )
        else:
            fn += 1
            mismatches.append(
                {
                    "audit_id": case["audit_id"],
                    "task_id": case["task_id"],
                    "type": "false_negative",
                    "raw_output": case["raw_output"],
                    "error_category": res.error_category.value if res.error_category else None,
                    "details": res.details,
                }
            )

    total = len(audit_cases)
    accuracy = (tp + tn) / total if total else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    fnr = fn / (fn + tp) if (fn + tp) else 0.0

    summary: dict[str, Any] = {
        "total_cases": total,
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "accuracy": round(accuracy, 4),
        "false_positive_rate": round(fpr, 4),
        "false_negative_rate": round(fnr, 4),
        "mismatches": mismatches,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    summary = run_audit()
    print("=== Verifier Audit Summary ===")
    print(f"Total cases : {summary['total_cases']}")
    print(f"TP / TN     : {summary['tp']} / {summary['tn']}")
    print(f"FP / FN     : {summary['fp']} / {summary['fn']}")
    print(f"Accuracy    : {summary['accuracy']:.2%}")
    print(f"FPR         : {summary['false_positive_rate']:.2%}")
    print(f"FNR         : {summary['false_negative_rate']:.2%}")
    print(f"Saved report: {DEFAULT_OUTPUT_PATH}")
    if summary["mismatches"]:
        print("\nMismatches:")
        for m in summary["mismatches"]:
            print(f"  - {m['audit_id']} ({m['task_id']}) [{m['type']}]: {m['details']}")


if __name__ == "__main__":
    main()
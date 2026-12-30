from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from src.schema import BenchmarkTask, ErrorCategory, ModelPrediction, VerificationResult
from src.verifier import verify_answer

DEFAULT_TASKS_PATH = Path("data/benchmark_tasks.json")
DEFAULT_MODEL_OUTPUTS_DIR = Path("data/model_outputs")
DEFAULT_RESULTS_PATH = Path("reports/results.json")


def load_tasks(tasks_path: Path = DEFAULT_TASKS_PATH) -> list[BenchmarkTask]:
    raw = json.loads(tasks_path.read_text(encoding="utf-8"))
    return [BenchmarkTask.model_validate(item) for item in raw]


def load_predictions(pred_path: Path) -> dict[str, ModelPrediction]:
    raw = json.loads(pred_path.read_text(encoding="utf-8"))
    preds: dict[str, ModelPrediction] = {}
    for item in raw:
        pred = ModelPrediction.model_validate(item)
        preds[pred.task_id] = pred
    return preds


def evaluate_model(
    model_name: str,
    tasks: list[BenchmarkTask],
    predictions: dict[str, ModelPrediction],
) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    topic_total: Counter[str] = Counter()
    topic_passed: Counter[str] = Counter()
    error_counts: Counter[str] = Counter()

    passed_total = 0

    for task in tasks:
        topic_name = task.topic.value
        topic_total[topic_name] += 1

        pred = predictions.get(task.task_id)
        if pred is None:
            res = VerificationResult(
                task_id=task.task_id,
                topic=topic_name,
                answer_type=task.answer_type.value,
                passed=False,
                error_category=ErrorCategory.FORMAT_ERROR,
                method="failed_parse",
                details="Missing model prediction for task.",
            )
        else:
            res = verify_answer(task, pred.raw_output)

        if res.passed:
            passed_total += 1
            topic_passed[topic_name] += 1
        elif res.error_category is not None:
            error_counts[res.error_category.value] += 1

        results.append(res.model_dump(mode="json"))

    total_tasks = len(tasks)
    pass_at_1 = passed_total / total_tasks if total_tasks else 0.0

    by_topic: dict[str, dict[str, Any]] = {}
    for topic_name, t_total in sorted(topic_total.items()):
        t_pass = topic_passed[topic_name]
        by_topic[topic_name] = {
            "passed": t_pass,
            "total": t_total,
            "pass_at_1": round(t_pass / t_total, 4) if t_total else 0.0,
        }

    return {
        "model_name": model_name,
        "passed": passed_total,
        "total": total_tasks,
        "pass_at_1": round(pass_at_1, 4),
        "by_topic": by_topic,
        "error_breakdown": dict(sorted(error_counts.items())),
        "task_results": results,
    }


def run_benchmark(
    tasks_path: Path = DEFAULT_TASKS_PATH,
    model_outputs_dir: Path = DEFAULT_MODEL_OUTPUTS_DIR,
    output_path: Path = DEFAULT_RESULTS_PATH,
) -> dict[str, Any]:
    tasks = load_tasks(tasks_path)
    pred_files = sorted(model_outputs_dir.glob("*.json"))
    if not pred_files:
        raise FileNotFoundError(f"No model output JSON files found in {model_outputs_dir}")

    models_summary: dict[str, Any] = {}
    overall_errors: Counter[str] = Counter()
    topic_list = sorted({t.topic.value for t in tasks})

    for pf in pred_files:
        model_name = pf.stem
        predictions = load_predictions(pf)
        model_res = evaluate_model(model_name, tasks, predictions)
        models_summary[model_name] = model_res
        for err_k, err_v in model_res["error_breakdown"].items():
            overall_errors[err_k] += err_v

    payload: dict[str, Any] = {
        "total_tasks": len(tasks),
        "topics": topic_list,
        "models": models_summary,
        "overall_error_counts": dict(sorted(overall_errors.items())),
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    payload = run_benchmark()
    print("=== Physics Verifier Harness — Benchmark Results ===")
    print(f"Tasks evaluated: {payload['total_tasks']}")
    print()
    for name, data in payload["models"].items():
        print(f"  {name:<25} pass@1 = {data['pass_at_1']*100:6.2f}% ({data['passed']}/{data['total']})")
    print()
    print(f"Saved detailed results to: {DEFAULT_RESULTS_PATH}")


if __name__ == "__main__":
    main()
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")  # Non-interactive backend for Windows/Linux/Docker/CI
import matplotlib.pyplot as plt

from src.schema import ErrorCategory

DEFAULT_RESULTS_PATH = Path("reports/results.json")
DEFAULT_SUMMARY_MD_PATH = Path("reports/summary.md")
DEFAULT_FIGURES_DIR = Path("reports/figures")


def _pretty_label(model_name: str) -> str:
    return model_name.replace("_", " ").title()


def write_markdown_summary(payload: dict[str, Any], out_path: Path) -> None:
    lines: list[str] = []
    lines.append("# Benchmark Evaluation Summary")
    lines.append("")
    lines.append(f"**Total tasks:** {payload['total_tasks']}")
    lines.append("")
    lines.append("## Overall pass@1")
    lines.append("")
    lines.append("| Model | Passed | Total | pass@1 |")
    lines.append("|---|---:|---:|---:|")
    for name, data in payload["models"].items():
        lines.append(
            f"| `{name}` | {data['passed']} | {data['total']} | {data['pass_at_1']*100:.1f}% |"
        )
    lines.append("")

    lines.append("## pass@1 by Topic")
    lines.append("")
    topics = payload["topics"]
    header = "| Topic | " + " | ".join(f"`{m}`" for m in payload["models"]) + " |"
    sep = "|---|" + "|".join(["---:"] * len(payload["models"])) + "|"
    lines.append(header)
    lines.append(sep)
    for topic in topics:
        row = [topic]
        for m_data in payload["models"].values():
            t_info = m_data["by_topic"].get(topic, {"pass_at_1": 0.0})
            row.append(f"{t_info['pass_at_1']*100:.1f}%")
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")

    lines.append("## Error Breakdown by Category")
    lines.append("")
    err_cats = [c.value for c in ErrorCategory]
    e_header = "| Error Category | " + " | ".join(f"`{m}`" for m in payload["models"]) + " | Total |"
    e_sep = "|---|" + "|".join(["---:"] * (len(payload["models"]) + 1)) + "|"
    lines.append(e_header)
    lines.append(e_sep)
    for cat in err_cats:
        counts = [m_data["error_breakdown"].get(cat, 0) for m_data in payload["models"].values()]
        total = sum(counts)
        if total == 0:
            continue
        lines.append(
            "| `" + cat + "` | " + " | ".join(str(c) for c in counts) + f" | {total} |"
        )
    lines.append("")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")


def plot_overall_pass_at_1(payload: dict[str, Any], out_path: Path) -> None:
    models = list(payload["models"].keys())
    scores = [payload["models"][m]["pass_at_1"] * 100 for m in models]
    labels = [_pretty_label(m) for m in models]

    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    bars = ax.bar(labels, scores, color=["#2563eb", "#0ea5e9", "#64748b"], width=0.55)
    ax.set_ylim(0, 105)
    ax.set_ylabel("pass@1 (%)")
    ax.set_title("Overall Physics Benchmark pass@1 (Replay Mode)")
    ax.grid(axis="y", linestyle="--", alpha=0.4)

    for bar, score in zip(bars, scores):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            score + 2,
            f"{score:.1f}%",
            ha="center",
            va="bottom",
            fontsize=10,
            fontweight="bold",
        )

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_pass_at_1_by_topic(payload: dict[str, Any], out_path: Path) -> None:
    topics = payload["topics"]
    models = list(payload["models"].keys())
    n_models = len(models)
    width = 0.25 if n_models >= 3 else 0.35
    x = list(range(len(topics)))

    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    colors = ["#2563eb", "#0ea5e9", "#64748b", "#f59e0b"]

    for i, model_name in enumerate(models):
        offset = (i - (n_models - 1) / 2) * width
        vals = [payload["models"][model_name]["by_topic"][t]["pass_at_1"] * 100 for t in topics]
        ax.bar(
            [xi + offset for xi in x],
            vals,
            width=width,
            label=_pretty_label(model_name),
            color=colors[i % len(colors)],
        )

    ax.set_xticks(x)
    ax.set_xticklabels(topics, rotation=15, ha="right")
    ax.set_ylim(0, 108)
    ax.set_ylabel("pass@1 (%)")
    ax.set_title("pass@1 by Physics Topic")
    ax.legend(frameon=False)
    ax.grid(axis="y", linestyle="--", alpha=0.4)

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_error_breakdown(payload: dict[str, Any], out_path: Path) -> None:
    err_counts = payload["overall_error_counts"]
    if not err_counts:
        return

    items = sorted(err_counts.items(), key=lambda kv: kv[1], reverse=True)
    cats = [k for k, _ in items]
    vals = [v for _, v in items]

    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    ax.barh(cats[::-1], vals[::-1], color="#dc2626", alpha=0.85)
    ax.set_xlabel("Failure Count (across all models)")
    ax.set_title("Verifier Failure Breakdown by Error Category")
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    for idx, val in enumerate(vals[::-1]):
        ax.text(val + 0.15, idx, str(val), va="center", fontsize=9)

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def generate_reports(
    results_path: Path = DEFAULT_RESULTS_PATH,
    summary_md_path: Path = DEFAULT_SUMMARY_MD_PATH,
    figures_dir: Path = DEFAULT_FIGURES_DIR,
) -> list[Path]:
    payload = json.loads(results_path.read_text(encoding="utf-8"))
    figures_dir.mkdir(parents=True, exist_ok=True)

    write_markdown_summary(payload, summary_md_path)

    outputs = [summary_md_path]
    p1 = figures_dir / "pass_at_1_overall.png"
    plot_overall_pass_at_1(payload, p1)
    outputs.append(p1)

    p2 = figures_dir / "pass_at_1_by_topic.png"
    plot_pass_at_1_by_topic(payload, p2)
    outputs.append(p2)

    p3 = figures_dir / "error_breakdown.png"
    plot_error_breakdown(payload, p3)
    if p3.exists():
        outputs.append(p3)

    return outputs


def main() -> None:
    if not DEFAULT_RESULTS_PATH.exists():
        raise FileNotFoundError(
            f"{DEFAULT_RESULTS_PATH} not found. Run `python -m src.runner` first."
        )
    outputs = generate_reports()
    print("=== Report Generation Complete ===")
    for path in outputs:
        print(f"  - {path}")


if __name__ == "__main__":
    main()
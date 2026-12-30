from pathlib import Path

from src.report import generate_reports
from src.runner import run_benchmark


def test_end_to_end_runner_and_report(tmp_path: Path):
    results_path = tmp_path / "results.json"
    summary_md_path = tmp_path / "summary.md"
    figures_dir = tmp_path / "figures"

    payload = run_benchmark(output_path=results_path)
    assert payload["total_tasks"] == 45
    assert len(payload["models"]) >= 2
    assert results_path.exists()

    outputs = generate_reports(
        results_path=results_path,
        summary_md_path=summary_md_path,
        figures_dir=figures_dir,
    )
    assert summary_md_path.exists()
    assert (figures_dir / "pass_at_1_overall.png").exists()
    assert (figures_dir / "pass_at_1_by_topic.png").exists()
    assert (figures_dir / "error_breakdown.png").exists()
    assert len(outputs) == 4
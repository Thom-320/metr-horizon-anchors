import csv
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "check_claims.py"
CLAIMS = REPO_ROOT / "claims.yaml"


def run_checker(*args: str):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_current_results_pass() -> None:
    result = run_checker()
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "doubling_time_all_tasks_variant_sota" in result.stdout
    assert "FAIL" not in result.stdout


def test_perturbed_result_fails(tmp_path: Path) -> None:
    shutil.copytree(REPO_ROOT / "results", tmp_path / "results")
    target = tmp_path / "results" / "doubling_by_variant.csv"

    with target.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        fieldnames = reader.fieldnames
    assert fieldnames is not None

    matched = 0
    for row in rows:
        if row["variant"] == "all" and row["sota_rule"] == "variant_sota":
            row["doubling_days"] = str(float(row["doubling_days"]) + 1.0)
            matched += 1
    assert matched == 1

    with target.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    result = run_checker("--root", str(tmp_path), "--claims", str(CLAIMS))
    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    assert "doubling_time_all_tasks_variant_sota" in result.stdout
    assert "FAIL" in result.stdout


def test_text_with_missing_claim_id_fails(tmp_path: Path) -> None:
    draft = tmp_path / "draft.md"
    draft.write_text(
        "Known value: {{doubling_time_all_tasks_variant_sota}}\n"
        "Missing value: {{not_a_claim}}\n",
        encoding="utf-8",
    )

    result = run_checker("--text", str(draft))
    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    assert "{{doubling_time_all_tasks_variant_sota}}" in result.stdout
    assert "RESOLVED" in result.stdout
    assert "{{not_a_claim}}" in result.stdout
    assert "MISSING" in result.stdout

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


def write_claims(path: Path, body: str) -> Path:
    path.write_text(body, encoding="utf-8")
    return path


def test_interval_aggregates_and_render(tmp_path: Path) -> None:
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "t.csv").write_text(
        "name,x,ci\n"
        "a,1.0,\"[-0.397, +0.032]\"\n"
        "b,3.0,\"4.06 [0.59, 393623.32]\"\n"
        "c,5.0,\"[1.5, 2.5]\"\n",
        encoding="utf-8",
    )
    claims = write_claims(
        tmp_path / "claims.yaml",
        "- {id: lo_a, source: results/t.csv, locator: {row: {name: a}, column: ci, interval: lo},"
        " expected: -0.397, tol: 0.0005, fmt: '{:+.1f}%', scale: 100, note: n}\n"
        "- {id: hi_b, source: results/t.csv, locator: {row: {name: b}, column: ci, interval: hi},"
        " expected: 393623, tol: 1, fmt: '{:,.0f}', note: n}\n"
        "- {id: med, source: results/t.csv, locator: {aggregate: median, column: x}, expected: 3, tol: 0, note: n}\n"
        "- {id: cnt, source: results/t.csv, locator: {aggregate: count, column: x,"
        " where: [{column: x, op: '>', value: 2}]}, expected: 2, tol: 0, note: n}\n",
    )
    draft = tmp_path / "draft.md"
    draft.write_text("Change {{lo_a}}, upper {{hi_b}}, median {{med}}, n={{cnt}}.\n", encoding="utf-8")
    out = tmp_path / "out.md"

    result = run_checker("--root", str(tmp_path), "--claims", str(claims), "--text", str(draft), "--render", str(out))
    assert result.returncode == 0, result.stdout + result.stderr
    assert out.read_text(encoding="utf-8") == "Change -39.7%, upper 393,623, median 3, n=2.\n"


def test_render_refuses_when_a_claim_fails(tmp_path: Path) -> None:
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "t.csv").write_text("name,x\na,1.0\n", encoding="utf-8")
    claims = write_claims(
        tmp_path / "claims.yaml",
        "- {id: x_a, source: results/t.csv, locator: {row: {name: a}, column: x}, expected: 2, tol: 0.1, note: n}\n",
    )
    draft = tmp_path / "draft.md"
    draft.write_text("Value {{x_a}}.\n", encoding="utf-8")
    out = tmp_path / "out.md"

    result = run_checker("--root", str(tmp_path), "--claims", str(claims), "--text", str(draft), "--render", str(out))
    assert result.returncode == 1, result.stdout + result.stderr
    assert not out.exists()


def test_unknown_claim_key_is_rejected(tmp_path: Path) -> None:
    claims = write_claims(
        tmp_path / "claims.yaml",
        "- {id: x, source: results/k2_summary.json, locator: p50_threshold, expected: 0.15, tol: 0, note: n, fmtt: '{}'}\n",
    )
    result = run_checker("--claims", str(claims))
    assert result.returncode == 1
    assert "unknown keys" in result.stderr

#!/usr/bin/env python3
"""Check headline numeric claims against files under results/."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z0-9_.:-]+)\s*\}\}")
REQUIRED_KEYS = {"id", "source", "locator", "expected", "tol", "note"}
OPTIONAL_KEYS = {"fmt", "scale", "section"}


class ClaimError(Exception):
    pass


@dataclass
class CheckResult:
    claim: dict[str, Any]
    found: Any = None
    passed: bool = False
    error: str | None = None


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ClaimError(f"cannot read {path}: {exc}") from exc


def load_claims(path: Path) -> list[dict[str, Any]]:
    try:
        data = yaml.safe_load(read_text(path))
    except yaml.YAMLError as exc:
        raise ClaimError(f"invalid YAML in {path}: {exc}") from exc
    if not isinstance(data, list):
        raise ClaimError(f"{path} must contain a top-level list of claims")

    claims: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(data, start=1):
        if not isinstance(item, dict):
            raise ClaimError(f"claim #{index} is not a mapping")
        missing = sorted(REQUIRED_KEYS - set(item))
        if missing:
            raise ClaimError(f"claim #{index} is missing keys: {', '.join(missing)}")
        unknown = sorted(set(item) - REQUIRED_KEYS - OPTIONAL_KEYS)
        if unknown:
            raise ClaimError(f"claim #{index} has unknown keys: {', '.join(unknown)}")
        claim_id = item["id"]
        if not isinstance(claim_id, str) or not claim_id:
            raise ClaimError(f"claim #{index} has an empty or non-string id")
        if claim_id in seen:
            raise ClaimError(f"duplicate claim id: {claim_id}")
        seen.add(claim_id)
        claims.append(item)
    return claims


def source_path(root: Path, source: Any) -> Path:
    if not isinstance(source, str) or not source.startswith("results/"):
        raise ClaimError(f"source must be a path under results/: {source!r}")
    path = (root / source).resolve()
    try:
        path.relative_to((root / "results").resolve())
    except ValueError as exc:
        raise ClaimError(f"source escapes results/: {source}") from exc
    if not path.is_file():
        raise ClaimError(f"source file does not exist: {source}")
    return path


def json_value(path: Path, locator: Any) -> Any:
    if not isinstance(locator, str) or not locator:
        raise ClaimError("JSON locator must be a non-empty dotted key path")
    try:
        current: Any = json.loads(read_text(path))
    except json.JSONDecodeError as exc:
        raise ClaimError(f"invalid JSON in {path}: {exc}") from exc

    for part in locator.split("."):
        if isinstance(current, dict):
            if part not in current:
                raise ClaimError(f"JSON key not found: {part!r} in {locator!r}")
            current = current[part]
        elif isinstance(current, list):
            if not part.isdigit():
                raise ClaimError(f"JSON list index must be numeric in {locator!r}")
            index = int(part)
            if index >= len(current):
                raise ClaimError(f"JSON list index out of range in {locator!r}")
            current = current[index]
        else:
            raise ClaimError(f"JSON path cannot continue at {part!r} in {locator!r}")
    return current


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    try:
        with path.open(newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))
    except (OSError, csv.Error) as exc:
        raise ClaimError(f"cannot read CSV {path}: {exc}") from exc


def match_one_row(rows: list[dict[str, str]], row_filter: Any) -> tuple[int, dict[str, str]]:
    if not isinstance(row_filter, dict) or not row_filter:
        raise ClaimError("CSV row filter must be a non-empty mapping")
    matches = []
    for index, row in enumerate(rows):
        if all(row.get(str(column)) == str(value) for column, value in row_filter.items()):
            matches.append((index, row))
    if len(matches) != 1:
        detail = ", ".join(f"{column}={value!r}" for column, value in row_filter.items())
        raise ClaimError(f"CSV row filter matched {len(matches)} rows (expected 1): {detail}")
    return matches[0]


def number(value: Any, label: str) -> float:
    if isinstance(value, bool):
        raise ClaimError(f"{label} is not numeric: {value!r}")
    if isinstance(value, (int, float)):
        result = float(value)
    elif isinstance(value, str):
        try:
            result = float(value.strip())
        except ValueError as exc:
            raise ClaimError(f"{label} is not numeric: {value!r}") from exc
    else:
        raise ClaimError(f"{label} is not numeric: {value!r}")
    if not math.isfinite(result):
        raise ClaimError(f"{label} is not finite: {value!r}")
    return result


AGGREGATES = {
    "sum": sum,
    "min": min,
    "max": max,
    "median": statistics.median,
    "count": len,
}
COMPARATORS = {
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
}
INTERVAL_RE = re.compile(r"\[\s*([^,\]]+?)\s*,\s*([^\]]+?)\s*\]")


def interval_bound(cell: str, which: Any) -> float:
    """Read one bound from a cell such as '[-0.397, +0.032]' or '4.06 [0.59, 393623.32]'."""
    if which not in ("lo", "hi"):
        raise ClaimError(f"interval must be 'lo' or 'hi', got {which!r}")
    match = INTERVAL_RE.search(cell)
    if not match:
        raise ClaimError(f"cell has no [lo, hi] interval: {cell!r}")
    return number(match.group(1 if which == "lo" else 2), f"interval {which}")


def row_passes(row: dict[str, str], where: Any) -> bool:
    if where is None:
        return True
    if not isinstance(where, list) or not where:
        raise ClaimError("where must be a non-empty list of {column, op, value} conditions")
    for cond in where:
        if not isinstance(cond, dict) or set(cond) != {"column", "op", "value"}:
            raise ClaimError(f"bad where condition: {cond!r}")
        if cond["op"] not in COMPARATORS:
            raise ClaimError(f"unsupported where op: {cond['op']!r}")
        if cond["column"] not in row:
            raise ClaimError(f"where column not found: {cond['column']!r}")
        left = number(row[cond["column"]], f"CSV column {cond['column']!r}")
        if not COMPARATORS[cond["op"]](left, number(cond["value"], "where value")):
            return False
    return True


def csv_value(path: Path, locator: Any) -> Any:
    if not isinstance(locator, dict):
        raise ClaimError("CSV locator must be a mapping")
    column = locator.get("column")
    if not isinstance(column, str) or not column:
        raise ClaimError("CSV locator requires a non-empty column name")

    rows = read_csv_rows(path)
    if not rows:
        raise ClaimError(f"CSV has no data rows: {path}")
    if column not in rows[0]:
        raise ClaimError(f"CSV column not found: {column!r}")

    has_row = "row" in locator
    has_aggregate = "aggregate" in locator
    if has_row == has_aggregate:
        raise ClaimError("CSV locator must contain exactly one of row or aggregate")

    if has_row:
        if "rows" in locator:
            raise ClaimError("CSV locator cannot combine row and rows")
        _, row = match_one_row(rows, locator["row"])
        if "interval" in locator:
            return interval_bound(row[column], locator["interval"])
        return row[column]

    aggregate = locator["aggregate"]
    if aggregate not in AGGREGATES:
        raise ClaimError(f"unsupported CSV aggregate: {aggregate!r}")

    row_filters = locator.get("rows")
    if row_filters is None:
        exact = locator.get("filter", {})
        if not isinstance(exact, dict):
            raise ClaimError("CSV filter must be a mapping of column to exact value")
        selected = [
            (index, row)
            for index, row in enumerate(rows)
            if all(row.get(str(c)) == str(v) for c, v in exact.items())
        ]
    else:
        if not isinstance(row_filters, list) or not row_filters:
            raise ClaimError("CSV rows must be a non-empty list of row filters")
        selected = []
        used_indexes: set[int] = set()
        for row_filter in row_filters:
            index, row = match_one_row(rows, row_filter)
            if index in used_indexes:
                raise ClaimError("CSV rows filters select the same row more than once")
            used_indexes.add(index)
            selected.append((index, row))

    selected = [(index, row) for index, row in selected if row_passes(row, locator.get("where"))]
    if aggregate == "count":
        return len(selected)
    columns = locator.get("columns", [column])
    if not isinstance(columns, list) or not columns or any(c not in rows[0] for c in columns):
        raise ClaimError(f"CSV columns must be a non-empty list of existing columns: {columns!r}")
    values = [number(row[c], f"CSV column {c!r}") for _, row in selected for c in columns]
    if not values:
        raise ClaimError("CSV aggregate selected no rows")
    return AGGREGATES[aggregate](values)


def compare(found: Any, expected: Any, tol: Any) -> bool:
    tolerance = number(tol, "tol")
    if tolerance < 0:
        raise ClaimError("tol must be non-negative")
    try:
        return abs(number(found, "found") - number(expected, "expected")) <= tolerance
    except ClaimError:
        return found == expected


def resolve_claim(root: Path, claim: dict[str, Any]) -> CheckResult:
    result = CheckResult(claim=claim)
    try:
        path = source_path(root, claim["source"])
        suffix = path.suffix.lower()
        if suffix == ".json":
            found = json_value(path, claim["locator"])
        elif suffix == ".csv":
            found = csv_value(path, claim["locator"])
        else:
            raise ClaimError(f"unsupported source type for {claim['source']}; use JSON or CSV")
        result.found = found
        result.passed = compare(found, claim["expected"], claim["tol"])
    except ClaimError as exc:
        result.error = str(exc)
    return result


def check_claims(claims: list[dict[str, Any]], root: Path) -> list[CheckResult]:
    return [resolve_claim(root, claim) for claim in claims]


def display_value(claim: dict[str, Any], value: Any) -> str:
    """Value as it should appear in prose: found * scale, formatted with fmt."""
    fmt = claim.get("fmt")
    if fmt is None:
        return format_value(value)
    try:
        scaled = number(value, "found") * number(claim.get("scale", 1), "scale")
    except ClaimError:
        scaled = value
    try:
        return str(fmt).format(scaled)
    except (ValueError, TypeError, IndexError, KeyError) as exc:
        raise ClaimError(f"bad fmt {fmt!r} for claim {claim['id']}: {exc}") from exc


def format_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return f"{value:.12g}"
    return str(value)


def print_results_table(results: list[CheckResult]) -> None:
    rows = []
    for result in results:
        rows.append(
            (
                str(result.claim["id"]),
                format_value(result.claim["expected"]),
                result.error if result.error else format_value(result.found),
                "PASS" if result.passed else "FAIL",
            )
        )
    headers = ("id", "expected", "found", "status")
    widths = [
        max([len(headers[column])] + [len(row[column]) for row in rows])
        for column in range(4)
    ]
    print(" | ".join(headers[column].ljust(widths[column]) for column in range(4)))
    print(" | ".join("-" * widths[column] for column in range(4)))
    for row in rows:
        print(" | ".join(row[column].ljust(widths[column]) for column in range(4)))


def scan_text(path: Path, results: list[CheckResult]) -> bool:
    try:
        text = read_text(path)
    except ClaimError as exc:
        print(f"text scan error: {exc}", file=sys.stderr)
        return False

    placeholders = []
    seen = set()
    for match in PLACEHOLDER_RE.finditer(text):
        claim_id = match.group(1)
        if claim_id not in seen:
            seen.add(claim_id)
            placeholders.append(claim_id)

    by_id = {str(result.claim["id"]): result for result in results}
    print("\ntext placeholders:")
    print("placeholder | resolved | status")
    print("----------- | -------- | ------")
    complete = True
    for claim_id in placeholders:
        result = by_id.get(claim_id)
        if result is None:
            print(f"{{{{{claim_id}}}}} |  | MISSING")
            complete = False
        elif result.error:
            print(f"{{{{{claim_id}}}}} |  | ERROR")
            complete = False
        else:
            status = "RESOLVED" if result.passed else "FAIL"
            if not result.passed:
                complete = False
            print(f"{{{{{claim_id}}}}} | {display_value(result.claim, result.found)} | {status}")
    if not placeholders:
        print("(none found)")
    return complete


def render_text(text_path: Path, out_path: Path, results: list[CheckResult]) -> None:
    """Write text_path to out_path with every {{claim_id}} replaced by its display value."""
    by_id = {str(result.claim["id"]): result for result in results}

    def replace(match: re.Match[str]) -> str:
        return display_value(by_id[match.group(1)].claim, by_id[match.group(1)].found)

    out_path.write_text(PLACEHOLDER_RE.sub(replace, read_text(text_path)), encoding="utf-8")
    print(f"\nrendered: {out_path}")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--claims", help="path to claims.yaml (default: <repo>/claims.yaml)")
    parser.add_argument("--root", help="repository root containing results/ (default: script's repo)")
    parser.add_argument("--text", help="Markdown file containing {{claim_id}} placeholders to resolve")
    parser.add_argument(
        "--render",
        help="with --text: write the text here with placeholders replaced, only if every claim passes",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    root = Path(args.root).resolve() if args.root else Path(__file__).resolve().parents[1]
    claims_path = Path(args.claims).resolve() if args.claims else root / "claims.yaml"

    try:
        claims = load_claims(claims_path)
    except ClaimError as exc:
        print(f"claim loading error: {exc}", file=sys.stderr)
        return 1

    results = check_claims(claims, root)
    print_results_table(results)
    claims_pass = all(result.passed for result in results)
    if args.render and not args.text:
        print("--render needs --text", file=sys.stderr)
        return 1
    try:
        text_pass = scan_text(Path(args.text), results) if args.text else True
        if args.render:
            if not (claims_pass and text_pass):
                print("\nnot rendered: some claims fail or placeholders do not resolve", file=sys.stderr)
                return 1
            render_text(Path(args.text), Path(args.render), results)
    except ClaimError as exc:
        print(f"render error: {exc}", file=sys.stderr)
        return 1
    return 0 if claims_pass and text_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())

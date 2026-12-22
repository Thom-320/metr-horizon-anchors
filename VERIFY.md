# Verification

`claims.yaml` lists machine-checkable headline claims, each tied to one CSV or JSON file under `results/`.
JSON locators are dotted key paths. CSV locators name a column; `row` filters must match exactly one row, and `interval: lo|hi` reads one bound from a cell such as `[-0.397, +0.032]`.
`aggregate` is one of `sum`, `min`, `max`, `median` or `count`, over the exact rows listed under `rows` or over every row that matches `filter` (exact values) and `where` (numeric `column`/`op`/`value` conditions); `columns` sums several columns.
Optional `fmt` (a Python format string) and `scale` say how the value is written into prose; the check always uses the raw value. `section` only groups claims.

Run the full pipeline and checks:
```sh
./setup.sh
./run.sh
.venv/bin/python scripts/check_claims.py
```

The checker exits 0 when all claims pass and 1 otherwise; use `--text draft.md` to validate `{{claim_id}}` placeholders.
Add `--render post.rendered.md` to write the draft with every placeholder replaced by its formatted value; nothing is written unless every claim passes and every placeholder resolves.
For pytest, run `uv pip install --python .venv/bin/python pytest==8.3.4` once, then `.venv/bin/python -m pytest -q`; tests use only local files.
GitHub Actions runs the same pipeline, claim check, and tests in `.github/workflows/verify.yml`.

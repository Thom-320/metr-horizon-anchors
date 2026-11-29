# Verification

`claims.yaml` lists machine-checkable headline claims, each tied to one CSV or JSON file under `results/`.
JSON locators are dotted key paths. CSV locators name a column; `row` filters must match exactly one row, while `aggregate: sum` sums the exact rows listed under `rows`.

Run the full pipeline and checks:
```sh
./setup.sh
./run.sh
.venv/bin/python scripts/check_claims.py
```

The checker exits 0 when all claims pass and 1 otherwise; use `--text draft.md` to validate `{{claim_id}}` placeholders.
For pytest, run `uv pip install --python .venv/bin/python pytest==8.3.4` once, then `.venv/bin/python -m pytest -q`; tests use only local files.
GitHub Actions runs the same pipeline, claim check, and tests in `.github/workflows/verify.yml`.

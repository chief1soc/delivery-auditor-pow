# delivery-auditor-pow
Deterministic Python delivery payout/mileage auditor with eval fixtures and AI review notes

- Deterministic Python CLI (`auditor.py`) for auditing delivery payout/mileage CSVs with normalized headers, `math.isfinite()` guards, duplicate-trip detection, and non-zero exit codes on `block` flags.
- Includes `sample.csv` and `evals.jsonl` covering normal, missing-field, zero-miles, low-yield, and prompt/scope-note edge cases.
- Review loop used Gemini for drafting/merging and Claude (capped at 250-word, no-rewrite prompts) for targeted bug/edge-case checks.
- Local execution verified (`python3 auditor.py sample.csv`): exited with status `1` on 2 `block` flags (`MISSING_OR_NONFINITE`, `INVALID_RANGE`) and 1 `warn` flag (`LOW_YIELD`).
- Deferred: V8 HTML simulator/state audit stays in a separate track to avoid mixing codebases.
- Automated eval runner (`python3 run_evals.py`) validates all 5 fixtures in `evals.jsonl` directly against `audit_delivery_rows()` (5/5 passing).

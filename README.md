# delivery-auditor-pow
Deterministic Python delivery payout/mileage auditor with eval fixtures and AI review notes

- Deterministic Python CLI (`auditor.py`) for auditing delivery payout/mileage CSVs with normalized headers, `math.isfinite()` guards, duplicate-trip detection, and non-zero exit codes on `block` flags.
- Includes `sample.csv` and `evals.jsonl` covering normal, missing-field, zero-miles, low-yield, and prompt/scope-note edge cases.
- Review loop used Gemini for drafting/merging and Claude (capped at 250-word, no-rewrite prompts) for targeted bug/edge-case checks.
- Pending local execution proof: run `python auditor.py sample.csv` and paste the JSON output/exit code here once verified.
- Deferred: V8 HTML simulator/state audit stays in a separate track to avoid mixing codebases.

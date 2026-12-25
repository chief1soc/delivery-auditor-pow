# Delivery Auditor

A small Python tool that checks a delivery payout CSV for missing numbers, impossible miles, duplicate trips, and low pay per mile.

This is a proof-of-work project: a deterministic command-line auditor, sample data, and eval fixtures a reviewer can run in under a minute.

## What it does

A driver or reviewer drops in a CSV with trip payouts and miles. The auditor:

- Normalizes headers and money formatting such as `$22.00`
- Rejects missing, non-numeric, or non-finite values
- Blocks zero or negative miles and negative payouts
- Warns on duplicate trips and low yield
- Ignores free-text notes so a note cannot change the math
- Prints a JSON summary and exits `1` if any row is blocked

No third-party packages. Python 3 is enough.

## Run it

```bash
python3 auditor.py sample.csv
python3 run_evals.py
```

`sample.csv` is supposed to fail. It contains a missing payout, zero miles, a low-yield trip, and a duplicate. A clean file exits `0`. A blocked file exits `1`. A missing or empty file exits `2`.

Optional floor:

```bash
python3 auditor.py sample.csv --min-per-mile 1.25
```

## CSV format

Required columns: `payout`, `miles`

Optional columns: `trip_id`, `date`, `notes`

```csv
trip_id,date,payout,miles,notes
T-1,2026-12-19,12.50,6.2,normal run
```

## Flags

| Code | Severity | Meaning |
| --- | --- | --- |
| `MISSING_OR_NONFINITE` | block | Payout or miles is missing, non-numeric, or not finite |
| `INVALID_RANGE` | block | Miles are zero/negative, or payout is negative |
| `DUPLICATE_TRIP` | warn | Same trip appeared earlier; skipped from totals |
| `LOW_YIELD` | warn | Pay per mile is below the floor, default `$1.00/mi` |

## Sample result

`python3 auditor.py sample.csv` currently reports 4 valid trips, 2 block flags, and 2 warnings, then exits `1`.

## Evals

`evals.jsonl` covers a normal trip, missing field, zero miles, negative payout, non-finite miles, low yield, currency formatting, ignored notes, and a duplicate trip.

```bash
python3 run_evals.py
```

Run `python3 run_evals.py` after any change. All 9 fixtures should pass.

## Why this exists

Delivery payouts are easy to misread in a spreadsheet. This tool makes the checks explicit, repeatable, and hard to game with a note in the margin.

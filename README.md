# Delivery Auditor

A local Python tool that checks delivery trips for bad payout rows, low pay per mile, and phantom miles. It can also cluster hazard reports, log distracting app events, and keep a simple review ledger.

This repo started as a CSV payout checker. It now covers the fuller driver-audit idea: quoted miles versus driven miles, dangerous road segments, and UX friction. It does not open Uber or DoorDash, and it does not overlay those apps. You feed it files you export or type yourself.

No third-party packages. Python 3 is enough.

## What it does

A driver or reviewer drops in a CSV with trip payouts and miles. The auditor:

- Normalizes headers and money formatting such as `$22.00`
- Rejects missing, non-numeric, or non-finite values
- Blocks zero or negative miles and negative payouts
- Warns on duplicate trips and low yield
- Warns on phantom mileage when driven miles jump past quoted miles without matching pay
- Ignores free-text notes so a note cannot change the math
- Prints a JSON summary and exits `1` if any row is blocked

Optional companion files can cluster hazard reports and log UX distraction events.

## Run it

```bash
python3 auditor.py sample.csv
python3 run_evals.py
```

Full packet, including hazards and UX logs:

```bash
python3 watch.py sample.csv --hazards sample_hazards.csv --ux sample_ux.csv
```

`sample.csv` is supposed to fail. It contains a missing payout, zero miles, a low-yield trip, a duplicate, and the San Antonio phantom-mileage case. A clean file exits `0`. A blocked file exits `1`. A missing or empty file exits `2`.

Optional floor:

```bash
python3 auditor.py sample.csv --min-per-mile 1.25
```

## CSV format

Required columns: `payout`, `miles`

Optional columns: `trip_id`, `date`, `notes`, `quoted_payout`, `quoted_miles`

```csv
trip_id,date,payout,miles,quoted_payout,quoted_miles,notes
T-1,2026-12-19,12.50,6.2,,,normal run
T-SA,2026-12-25,6.40,10.16,6.09,4.1,quoted 4.1 mi, driven 10.16 mi
```

`payout` and `miles` are the final / driven numbers. `quoted_payout` and `quoted_miles` are the offer numbers, when you have them.

## Flags

| Code | Severity | Meaning |
| --- | --- | --- |
| `MISSING_OR_NONFINITE` | block | Payout or miles is missing, non-numeric, or not finite |
| `INVALID_RANGE` | block | Miles are zero/negative, or payout is negative |
| `DUPLICATE_TRIP` | warn | Same trip appeared earlier; skipped from totals |
| `LOW_YIELD` | warn | Pay per mile is below the floor, default `$1.00/mi` |
| `PHANTOM_MILEAGE` | warn | Driven miles beat quoted miles by 1.5 mi or 15%, and pay did not keep up |

Phantom-mileage math also reports extra miles, quoted `$ / mi`, effective `$ / mi`, and the pay gap versus a proportional payout.

## Sample result

`python3 auditor.py sample.csv` currently reports 5 valid trips, 2 block flags, and 4 warnings, then exits `1`. The San Antonio row is one of those warnings: 10.16 driven miles versus 4.10 quoted miles, `$0.63/mi`.

## Hazard and UX files

`sample_hazards.csv` uses `zone_id`, `segment`, `tag`, and `u_turn_or_reversal_count`. A segment becomes a bad map node after 2 reports, or after 2 reversals.

`sample_ux.csv` uses `event_type`: `offer_obscured_turn` or `pause_buried`.

## Ledger

`ledger.py` tracks a discrepancy credit through `pending_review` → `verified` → `redeemable` → `paid_out`. Verification needs corroboration and respects daily and weekly caps. This is a local record only. It does not send money.

## Evals

`evals.jsonl` covers the original payout checks plus phantom mileage, a fairly paid longer route, hazard clustering, UX logging, and ledger rules.

```bash
python3 run_evals.py
```

Run `python3 run_evals.py` after any change. All 15 fixtures should pass.

## Why this exists

Delivery payouts are easy to misread in a spreadsheet. A quoted 4.1-mile offer can become a 10-mile drive with almost no extra pay. This tool makes those checks explicit, repeatable, and hard to game with a note in the margin.

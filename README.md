# True Miles

True Miles is a local Python auditor for Uber Eats and DoorDash trips. It checks payout rows, compares quoted miles with driven miles, clusters hazard reports, logs distracting app events, and caps any review claim at a percentage of lost wages.

The GitHub repo is still `delivery-auditor-pow`. True Miles is the product name.

It does not open Uber or DoorDash, and it does not overlay those apps. You feed it files you export or type yourself. No third-party packages. Python 3 is enough.

## 30-second explanation

A San Antonio offer said 4.1 miles for $6.09. The drive was 10.16 miles and paid about $6.40. Pay barely moved, miles more than doubled. True Miles flags that gap, shows the lost wages, and keeps any claim from paying more than 25% of those lost wages.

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

Full packet, including hazards, UX logs, and capped claims:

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

Optional columns: `trip_id`, `date`, `notes`, `quoted_payout`, `quoted_miles`, `platform`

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

Phantom-mileage math also reports extra miles, quoted `$ / mi`, effective `$ / mi`, and lost wages versus a proportional payout.

## Sample result

`python3 auditor.py sample.csv` currently reports 5 valid trips, 2 block flags, and 4 warnings, then exits `1`. The San Antonio row is one of those warnings: 10.16 driven miles versus 4.10 quoted miles, `$0.63/mi`. Lost wages on that trip are about `$8.69`.

## Hazard and UX files

`sample_hazards.csv` uses `zone_id`, `segment`, `tag`, and `u_turn_or_reversal_count`. A segment becomes a bad map node after 2 reports, or after 2 reversals.

`sample_ux.csv` uses `event_type`: `offer_obscured_turn` or `pause_buried`.

## Ledger and claim cap

`ledger.py` tracks a discrepancy credit through `pending_review` → `verified` → `redeemable` → `paid_out`. Verification needs corroboration and respects daily and weekly caps.

A claim cannot exceed 25% of that trip's lost wages. On the San Antonio sample, lost wages are `$8.69`, so the claim cap is `$2.17`. A `$2.18` claim is rejected. This is a local record only. It does not send money.

Change the cap with:

```bash
python3 watch.py sample.csv --claim-percent 0.10
```

## Evals

`evals.jsonl` covers the original payout checks plus phantom mileage, a fairly paid longer route, hazard clustering, UX logging, ledger rules, and the lost-wage claim cap.

```bash
python3 run_evals.py
```

Run `python3 run_evals.py` after any change. All 16 fixtures should pass.

## Why this exists

Delivery payouts are easy to misread in a spreadsheet. A quoted 4.1-mile offer can become a 10-mile drive with almost no extra pay. True Miles makes those checks explicit, repeatable, and hard to game with a note in the margin.

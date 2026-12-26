# True Miles

True Miles is a local proof-of-work auditor for Uber Eats and DoorDash trips. It checks payout rows, compares quoted miles with driven miles, reads driver-saved screenshots, locks the confirmed record, and pays a sample stipend only after that proof checks out.

The GitHub repo is still `delivery-auditor-pow`. True Miles is the product name.

It does not open Uber or DoorDash, and it does not overlay those apps. The wallet and payouts in this repo are sample proof-of-work only. They do not move real money.

## 30-second explanation

A San Antonio offer said 4.1 miles for $6.09. The drive was 10.16 miles and paid about $6.40. Pay barely moved, miles more than doubled. True Miles flags that gap, shows the calculated unpaid amount if the quoted rate had followed the real miles, and keeps any sample claim from paying more than 10% of that gap.

## What it does

- Audits a trip CSV
- Reads offer and completion screenshots
- Asks the driver to confirm the numbers
- Locks the original screenshots with timestamps and fingerprints
- Corroborates a claim only when the locked screenshots, confirmed numbers, CSV row, and quoted-versus-driven gap all match
- Caps a sample claim at 10% of the calculated gap
- Pays that sample stipend from a local proof-of-work wallet

## Run it

```bash
python3 auditor.py sample.csv
python3 run_evals.py
```

Read the sample screenshots:

```bash
python3 capture.py --trip-id T-SA --offer sample_evidence/T-SA-offer.png --completion sample_evidence/T-SA-completion.png --read
```

Confirm and lock the record:

```bash
python3 capture.py --trip-id T-SA --offer sample_evidence/T-SA-offer.png --completion sample_evidence/T-SA-completion.png --date 2026-12-25 --pickup-area "Culebra Rd Whataburger" --dropoff-area "Pyrite Cyn" --confirm
```

Check corroboration, then pay the sample stipend:

```bash
python3 corroborate.py sample.csv --trip-id T-SA
python3 payout.py sample.csv --trip-id T-SA
```

Full packet:

```bash
python3 watch.py sample.csv --hazards sample_hazards.csv --ux sample_ux.csv
```

`sample.csv` is supposed to fail. A clean file exits `0`. A blocked file exits `1`. A missing or empty file exits `2`.

## CSV format

Required columns: `payout`, `miles`

Optional columns: `trip_id`, `date`, `platform`, `notes`, `quoted_payout`, `quoted_miles`, `base_pay`, `tip`, `duration_sec`, `pickup_area`, `dropoff_area`, `route_note`

Do not put a customer name, phone number, or full home address in the file.

## Flags

| Code | Severity | Meaning |
| --- | --- | --- |
| `MISSING_OR_NONFINITE` | block | Payout or miles is missing, non-numeric, or not finite |
| `INVALID_RANGE` | block | Miles are zero/negative, or payout is negative |
| `DUPLICATE_TRIP` | warn | Same trip appeared earlier; skipped from totals |
| `LOW_YIELD` | warn | Pay per mile is below the floor, default `$1.00/mi` |
| `PHANTOM_MILEAGE` | warn | Driven miles beat quoted miles by 1.5 mi or 15%, and pay did not keep up |

## Sample result

`python3 auditor.py sample.csv` currently reports 5 valid trips, 2 block flags, and 4 warnings, then exits `1`. The San Antonio row is 10.16 driven miles versus 4.10 quoted miles, `$0.63/mi`.

The calculated gap on that trip is about `$8.69`. That is not cash taken out of the `$6.40` payout. It is the difference between `$6.40` and what the trip would have paid if the quoted `$1.49/mi` rate had covered all 10.16 driven miles.

## Screenshot reading

The driver takes two screenshots. True Miles reads them with the Mac screenshot reader, then waits for confirmation. After `--confirm`, it copies the originals into `records/<trip_id>/`, stores a SHA-256 fingerprint for each file, and writes `record.json`. Confirming numbers that do not match the screenshots will not lock the record. Real records stay local. `records/` is gitignored.

## Corroboration

A sample payout no longer depends on a `--corroborated` switch. `corroborate.py` checks four things:

- The offer and completion screenshots are locked, and the files still match their fingerprints
- The confirmed miles and pay match what the screenshot reader finds
- The CSV row matches the locked record
- The trip still shows a quoted-versus-driven pay gap

If any check fails, the sample wallet does not pay.

## Sample wallet and payouts

`payout.py` uses a local sample wallet that starts at `$25.00`. On the San Antonio trip, the 10% cap is `$0.87`, so a corroborated payout leaves `$24.13` in the sample wallet. This is proof-of-work bookkeeping. It does not send real money and it does not recover funds from Uber or DoorDash.

## Evals

```bash
python3 run_evals.py
```

Run `python3 run_evals.py` after any change. All 26 fixtures should pass.

## Why this exists

Delivery payouts are easy to misread in a spreadsheet. A quoted 4.1-mile offer can become a 10-mile drive with almost no extra pay. True Miles makes those checks explicit, repeatable, and hard to game with a note in the margin.
## Roadmap
- **Community data layer (planned):** Optional, anonymized uploads of corroborated mileage gaps and verified road hazards so drivers in the same city can build a shared ground-truth map of construction detours, damaged or impassable roads, and underpaid routes.
- **Proof & privacy standards:** Community submissions will require the same screenshot-corroboration checks to keep bad data out, and will never include customer names, phone numbers, or full home addresses.
- **Hyper-local rollout:** Intended to start with dense driver coverage in a single market (such as San Antonio) before expanding further.

import argparse
import csv
import json
import sys
from pathlib import Path

from auditor import audit_delivery_rows
from hazards import aggregate_hazards, load_hazard_csv
from ledger import DEFAULT_CLAIM_PERCENT, claims_from_trips, export_packet
from ux_log import audit_ux_events, load_ux_csv


def _read_csv(path: str):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the fuller delivery audit: payouts, phantom miles, hazards, and UX events."
    )
    parser.add_argument("csv_path", help="Trip CSV with payout and miles")
    parser.add_argument("--hazards", help="Optional hazard CSV")
    parser.add_argument("--ux", help="Optional UX distraction CSV")
    parser.add_argument("--min-per-mile", type=float, default=1.0)
    parser.add_argument(
        "--claim-percent",
        type=float,
        default=DEFAULT_CLAIM_PERCENT,
        help="Maximum claim as a share of lost wages, default 0.25",
    )
    parser.add_argument("--export", help="Write an anonymized JSON packet to this path")
    args = parser.parse_args()

    try:
        trip_rows = _read_csv(args.csv_path)
    except FileNotFoundError:
        print(f"CSV not found: {args.csv_path}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"Could not read CSV: {exc}", file=sys.stderr)
        return 2

    if not trip_rows:
        print("CSV has no data rows.", file=sys.stderr)
        return 2

    trip_result = audit_delivery_rows(trip_rows, min_per_mile=args.min_per_mile)
    hazard_result = aggregate_hazards(load_hazard_csv(args.hazards)) if args.hazards else None
    ux_result = audit_ux_events(load_ux_csv(args.ux)) if args.ux else None
    ledger_entries = claims_from_trips(trip_result["trips"], claim_percent=args.claim_percent)
    packet = {
        "trips": trip_result,
        "hazards": hazard_result,
        "ux": ux_result,
        "ledger": ledger_entries,
    }
    print(json.dumps(packet, indent=2))

    if args.export:
        export = export_packet(
            trip_result["trips"],
            trip_result["flags"],
            hazards=hazard_result,
            ux=ux_result,
            ledger_entries=ledger_entries,
        )
        Path(args.export).write_text(json.dumps(export, indent=2) + "\n", encoding="utf-8")

    blocked = any(flag["severity"] == "block" for flag in trip_result["flags"])
    return 1 if blocked else 0


if __name__ == "__main__":
    sys.exit(main())

import argparse
import csv
import json
import sys
from pathlib import Path

from auditor import audit_delivery_rows
from ledger import LedgerError, lost_wages_from_trip
from wallet import DEFAULT_WALLET, WalletError, load_wallet, pay_driver, save_wallet


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Pay a proof-of-work sample stipend from the local True Miles wallet."
    )
    parser.add_argument("csv_path", help="Trip CSV")
    parser.add_argument("--trip-id", required=True)
    parser.add_argument("--corroborated", action="store_true")
    parser.add_argument("--wallet", default=str(DEFAULT_WALLET))
    args = parser.parse_args()

    try:
        with open(args.csv_path, newline="", encoding="utf-8-sig") as handle:
            rows = list(csv.DictReader(handle))
    except OSError as exc:
        print(f"Could not read CSV: {exc}", file=sys.stderr)
        return 2

    result = audit_delivery_rows(rows)
    trip = next((item for item in result["trips"] if item.get("trip_id") == args.trip_id), None)
    if trip is None:
        print(f"Trip not found: {args.trip_id}", file=sys.stderr)
        return 2

    lost = lost_wages_from_trip(trip)
    wallet_path = Path(args.wallet)
    wallet = load_wallet(wallet_path)
    try:
        payout = pay_driver(
            wallet,
            trip_id=args.trip_id,
            lost_wages=lost,
            corroborated=args.corroborated,
        )
    except (WalletError, LedgerError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    save_wallet(wallet, wallet_path)
    print(json.dumps({"payout": payout, "wallet_balance": wallet["balance"], "real_money": False}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

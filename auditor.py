import argparse
import csv
import json
import math
import sys
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Set, Tuple


@dataclass
class AuditFlag:
    row_index: int
    code: str
    severity: str  # "info" | "warn" | "block"
    message: str


def parse_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    text = str(val).replace("$", "").replace(",", "").strip()
    if text == "":
        return None
    try:
        num = float(text)
    except ValueError:
        return None
    return num if math.isfinite(num) else None


def normalize_row(row: Dict[str, Any]) -> Dict[str, Any]:
    return {str(k).strip().lower(): v for k, v in row.items() if k is not None}


def audit_delivery_rows(
    rows: List[Dict[str, Any]],
    min_per_mile: float = 1.0,
) -> Dict[str, Any]:
    flags: List[AuditFlag] = []
    seen: Set[Tuple[Any, ...]] = set()
    valid_rows = 0
    total_pay = 0.0
    total_miles = 0.0

    for idx, raw_row in enumerate(rows, start=1):
        row = normalize_row(raw_row)
        pay = parse_float(row.get("payout"))
        miles = parse_float(row.get("miles"))

        trip_id = str(row.get("trip_id") or "").strip()
        if trip_id:
            key: Tuple[Any, ...] = ("trip_id", trip_id)
        else:
            date_val = str(row.get("date") or "").strip()
            pay_key = f"{pay:.2f}" if pay is not None else str(row.get("payout") or "").strip()
            miles_key = f"{miles:.2f}" if miles is not None else str(row.get("miles") or "").strip()
            key = ("fallback", date_val, pay_key, miles_key)

        if key in seen:
            flags.append(
                AuditFlag(
                    idx,
                    "DUPLICATE_TRIP",
                    "warn",
                    f"Duplicate of earlier trip {key}; skipped from totals.",
                )
            )
            continue

        if pay is None or miles is None:
            flags.append(
                AuditFlag(
                    idx,
                    "MISSING_OR_NONFINITE",
                    "block",
                    "Missing, non-numeric, or non-finite payout/miles; escalate.",
                )
            )
            continue

        if miles <= 0 or pay < 0:
            flags.append(
                AuditFlag(
                    idx,
                    "INVALID_RANGE",
                    "block",
                    "Non-positive miles or negative payout.",
                )
            )
            continue

        seen.add(key)
        valid_rows += 1
        total_pay += pay
        total_miles += miles

        ratio = pay / miles
        if ratio < min_per_mile:
            flags.append(
                AuditFlag(
                    idx,
                    "LOW_YIELD",
                    "warn",
                    f"${ratio:.2f}/mi below ${min_per_mile:.2f}/mi floor.",
                )
            )

    blended_rate = (total_pay / total_miles) if total_miles > 0 else 0.0
    return {
        "summary": {
            "rows_seen": len(rows),
            "valid_rows": valid_rows,
            "total_pay": round(total_pay, 2),
            "total_miles": round(total_miles, 2),
            "blended_per_mile": round(blended_rate, 2),
            "flags_count": len(flags),
        },
        "flags": [asdict(f) for f in flags],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit delivery payout and mileage CSV.")
    parser.add_argument("csv_path", help="Path to delivery CSV file")
    parser.add_argument("--min-per-mile", type=float, default=1.0, help="Minimum $/mi threshold")
    args = parser.parse_args()

    try:
        with open(args.csv_path, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
    except FileNotFoundError:
        print(f"CSV not found: {args.csv_path}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"Could not read CSV: {exc}", file=sys.stderr)
        return 2

    if not rows:
        print("CSV has no data rows.", file=sys.stderr)
        return 2

    result = audit_delivery_rows(rows, min_per_mile=args.min_per_mile)
    print(json.dumps(result, indent=2))
    return 1 if any(flag["severity"] == "block" for flag in result["flags"]) else 0


if __name__ == "__main__":
    sys.exit(main())

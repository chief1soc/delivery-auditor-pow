import argparse
import csv
import json
import math
import sys
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Set, Tuple


PHANTOM_MILE_DELTA = 1.5
PHANTOM_MILE_RATIO = 1.15
PAY_KEEP_UP_RATIO = 0.90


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


def _quoted_values(row: Dict[str, Any]) -> Tuple[Optional[float], Optional[float], bool]:
    quoted_miles_raw = row.get("quoted_miles")
    quoted_payout_raw = row.get("quoted_payout")
    has_quoted = any(
        str(value).strip() != ""
        for value in (quoted_miles_raw, quoted_payout_raw)
        if value is not None
    )
    return parse_float(quoted_miles_raw), parse_float(quoted_payout_raw), has_quoted


def phantom_mileage_metrics(
    quoted_miles: float,
    actual_miles: float,
    quoted_payout: Optional[float],
    actual_payout: float,
) -> Dict[str, float]:
    uncompensated = actual_miles - quoted_miles
    quoted_rate = (quoted_payout / quoted_miles) if quoted_payout is not None and quoted_miles > 0 else 0.0
    effective_rate = actual_payout / actual_miles if actual_miles > 0 else 0.0
    expected_pay = (
        quoted_payout * (actual_miles / quoted_miles)
        if quoted_payout is not None and quoted_miles > 0
        else actual_payout
    )
    return {
        "quoted_miles": round(quoted_miles, 2),
        "actual_miles": round(actual_miles, 2),
        "uncompensated_miles": round(uncompensated, 2),
        "quoted_rate_per_mi": round(quoted_rate, 2),
        "effective_rate_per_mi": round(effective_rate, 2),
        "variance_delta_usd": round(actual_payout - expected_pay, 2),
        "mile_ratio": round(actual_miles / quoted_miles, 3) if quoted_miles > 0 else 0.0,
    }


def is_phantom_mileage(
    quoted_miles: float,
    actual_miles: float,
    quoted_payout: Optional[float],
    actual_payout: float,
    mile_delta: float = PHANTOM_MILE_DELTA,
    mile_ratio: float = PHANTOM_MILE_RATIO,
) -> bool:
    if quoted_miles <= 0:
        return False
    delta = actual_miles - quoted_miles
    ratio = actual_miles / quoted_miles
    distance_jump = delta >= mile_delta or ratio >= mile_ratio
    if not distance_jump:
        return False
    if quoted_payout is None or quoted_payout <= 0:
        return True
    pay_ratio = actual_payout / quoted_payout
    return pay_ratio < (ratio * PAY_KEEP_UP_RATIO)


def audit_delivery_rows(
    rows: List[Dict[str, Any]],
    min_per_mile: float = 1.0,
) -> Dict[str, Any]:
    flags: List[AuditFlag] = []
    trips: List[Dict[str, Any]] = []
    seen: Set[Tuple[Any, ...]] = set()
    valid_rows = 0
    total_pay = 0.0
    total_miles = 0.0

    for idx, raw_row in enumerate(rows, start=1):
        row = normalize_row(raw_row)
        pay = parse_float(row.get("payout"))
        miles = parse_float(row.get("miles"))
        quoted_miles, quoted_payout, has_quoted = _quoted_values(row)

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

        if has_quoted and (quoted_miles is None or quoted_miles <= 0):
            flags.append(
                AuditFlag(
                    idx,
                    "MISSING_OR_NONFINITE",
                    "block",
                    "Quoted miles are missing, non-numeric, or not positive.",
                )
            )
            continue

        seen.add(key)
        valid_rows += 1
        total_pay += pay
        total_miles += miles

        trip_detail: Dict[str, Any] = {
            "row_index": idx,
            "trip_id": trip_id,
            "date": str(row.get("date") or "").strip(),
            "platform": str(row.get("platform") or "").strip(),
            "payout": round(pay, 2),
            "miles": round(miles, 2),
            "quoted_payout": quoted_payout,
            "quoted_miles": quoted_miles,
            "base_pay": parse_float(row.get("base_pay")),
            "tip": parse_float(row.get("tip")),
            "duration_sec": parse_float(row.get("duration_sec") or row.get("duration")),
            "pickup_area": str(row.get("pickup_area") or "").strip(),
            "dropoff_area": str(row.get("dropoff_area") or "").strip(),
            "route_note": str(row.get("route_note") or "").strip(),
            "offer_screenshot": str(row.get("offer_screenshot") or "").strip(),
            "completion_screenshot": str(row.get("completion_screenshot") or "").strip(),
            "rate_per_mi": round(pay / miles, 2),
        }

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

        if quoted_miles is not None:
            metrics = phantom_mileage_metrics(quoted_miles, miles, quoted_payout, pay)
            trip_detail["phantom_mileage"] = metrics
            if is_phantom_mileage(quoted_miles, miles, quoted_payout, pay):
                flags.append(
                    AuditFlag(
                        idx,
                        "PHANTOM_MILEAGE",
                        "warn",
                        (
                            f"Driven {metrics['actual_miles']:.2f} mi vs quoted "
                            f"{metrics['quoted_miles']:.2f} mi "
                            f"({metrics['uncompensated_miles']:.2f} extra miles) "
                            f"without matching pay."
                        ),
                    )
                )

        trips.append(trip_detail)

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
        "trips": trips,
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

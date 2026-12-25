import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from auditor import audit_delivery_rows, is_phantom_mileage, parse_float
from capture import DEFAULT_RECORDS, CaptureError, file_sha256, load_record
from ledger import lost_wages_from_trip
from ocr import MATCH_FIELDS, OcrError, fields_match_ocr, numbers_match, read_trip_screenshots


class CorroborationError(ValueError):
    pass


def _screenshot_path(record: Dict[str, Any], key: str, records_dir: Path, trip_id: str) -> Optional[Path]:
    meta = record.get(key) or {}
    stored = Path(str(meta.get("stored_path") or ""))
    if stored.is_file():
        return stored
    fallback_name = "offer.png" if key == "offer_screenshot" else "completion.png"
    fallback = records_dir / trip_id / fallback_name
    if fallback.is_file():
        return fallback
    original = str(meta.get("original_name") or "").strip()
    if original:
        named = records_dir / trip_id / original
        if named.is_file():
            return named
    return None


def _screenshot_intact(record: Dict[str, Any], key: str, records_dir: Path, trip_id: str) -> bool:
    meta = record.get(key) or {}
    path = _screenshot_path(record, key, records_dir, trip_id)
    expected = str(meta.get("sha256") or "").strip()
    return bool(path and expected and file_sha256(path) == expected)


def corroborate_trip(
    trip: Dict[str, Any],
    records_dir: Path = DEFAULT_RECORDS,
) -> Dict[str, Any]:
    trip_id = str(trip.get("trip_id") or "").strip()
    reasons: List[str] = []
    if not trip_id:
        return {
            "trip_id": "",
            "corroborated": False,
            "reasons": ["Corroboration needs a trip_id."],
            "lost_wages": 0.0,
        }

    try:
        record = load_record(trip_id, records_dir=records_dir)
    except CaptureError:
        return {
            "trip_id": trip_id,
            "corroborated": False,
            "reasons": ["No locked screenshot record for this trip."],
            "lost_wages": lost_wages_from_trip(trip),
        }

    if not record.get("driver_confirmed"):
        reasons.append("Driver has not confirmed the screenshot numbers.")

    for key, label in (
        ("offer_screenshot", "Offer screenshot"),
        ("completion_screenshot", "Completion screenshot"),
    ):
        if not _screenshot_intact(record, key, records_dir, trip_id):
            reasons.append(f"{label} is missing or no longer matches the locked fingerprint.")

    offer_path = _screenshot_path(record, "offer_screenshot", records_dir, trip_id)
    completion_path = _screenshot_path(record, "completion_screenshot", records_dir, trip_id)
    extracted: Dict[str, Any] = {}
    if offer_path and completion_path:
        try:
            extracted = read_trip_screenshots(offer_path, completion_path)
        except OcrError as exc:
            reasons.append(f"Could not read locked screenshots: {exc}")
        else:
            reasons.extend(fields_match_ocr(record, extracted))
    else:
        reasons.append("Locked screenshots are missing.")

    for name in MATCH_FIELDS:
        if not numbers_match(trip.get(name), record.get(name)):
            reasons.append(f"CSV {name} does not match the locked record.")

    quoted_miles = parse_float(trip.get("quoted_miles"))
    miles = parse_float(trip.get("miles"))
    quoted_payout = parse_float(trip.get("quoted_payout"))
    payout = parse_float(trip.get("payout"))
    lost = lost_wages_from_trip(trip)
    if (
        quoted_miles is None
        or miles is None
        or payout is None
        or not is_phantom_mileage(quoted_miles, miles, quoted_payout, payout)
        or lost <= 0
    ):
        reasons.append("Trip does not show a quoted-versus-driven pay gap.")

    return {
        "trip_id": trip_id,
        "corroborated": not reasons,
        "reasons": reasons,
        "lost_wages": lost,
        "locked_at": record.get("locked_at"),
        "offer_sha256": (record.get("offer_screenshot") or {}).get("sha256"),
        "completion_sha256": (record.get("completion_screenshot") or {}).get("sha256"),
    }


def require_corroboration(trip: Dict[str, Any], records_dir: Path = DEFAULT_RECORDS) -> Dict[str, Any]:
    result = corroborate_trip(trip, records_dir=records_dir)
    if not result["corroborated"]:
        raise CorroborationError(" ".join(result["reasons"]) or "Trip is not corroborated.")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check whether a True Miles trip has locked screenshot proof."
    )
    parser.add_argument("csv_path", help="Trip CSV")
    parser.add_argument("--trip-id", required=True)
    parser.add_argument("--records-dir", default=str(DEFAULT_RECORDS))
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

    check = corroborate_trip(trip, records_dir=Path(args.records_dir))
    print(json.dumps(check, indent=2))
    return 0 if check["corroborated"] else 1


if __name__ == "__main__":
    sys.exit(main())

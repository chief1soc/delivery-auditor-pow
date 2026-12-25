import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from ocr import OcrError, fields_match_ocr, read_trip_screenshots


ROOT = Path(__file__).resolve().parent
DEFAULT_RECORDS = ROOT / "records"


class CaptureError(ValueError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _copy_original(src: Path, dest: Path) -> Dict[str, Any]:
    if not src.is_file():
        raise CaptureError(f"Screenshot not found: {src}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    return {
        "original_name": src.name,
        "stored_path": str(dest),
        "sha256": file_sha256(dest),
        "bytes": dest.stat().st_size,
        "captured_at": utc_now(),
    }


def capture_trip(
    trip_id: str,
    offer_screenshot: Path,
    completion_screenshot: Path,
    fields: Dict[str, Any],
    records_dir: Path = DEFAULT_RECORDS,
) -> Dict[str, Any]:
    trip_id = str(trip_id).strip()
    if not trip_id:
        raise CaptureError("Capture needs a trip_id.")

    trip_dir = records_dir / trip_id
    offer_meta = _copy_original(offer_screenshot, trip_dir / f"offer{offer_screenshot.suffix or '.png'}")
    completion_meta = _copy_original(
        completion_screenshot,
        trip_dir / f"completion{completion_screenshot.suffix or '.png'}",
    )

    record = {
        "trip_id": trip_id,
        "locked_at": utc_now(),
        "platform": str(fields.get("platform") or "").strip(),
        "date": str(fields.get("date") or "").strip(),
        "quoted_miles": fields.get("quoted_miles"),
        "quoted_payout": fields.get("quoted_payout"),
        "miles": fields.get("miles"),
        "payout": fields.get("payout"),
        "base_pay": fields.get("base_pay"),
        "tip": fields.get("tip"),
        "duration_sec": fields.get("duration_sec"),
        "pickup_area": str(fields.get("pickup_area") or "").strip(),
        "dropoff_area": str(fields.get("dropoff_area") or "").strip(),
        "route_note": str(fields.get("route_note") or "").strip(),
        "notes": str(fields.get("notes") or "").strip(),
        "offer_screenshot": offer_meta,
        "completion_screenshot": completion_meta,
        "ocr": fields.get("ocr") or {},
        "driver_confirmed": True,
    }
    record_path = trip_dir / "record.json"
    record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    record["record_path"] = str(record_path)
    record["record_sha256"] = file_sha256(record_path)
    return record


def load_record(trip_id: str, records_dir: Path = DEFAULT_RECORDS) -> Dict[str, Any]:
    path = records_dir / trip_id / "record.json"
    if not path.is_file():
        raise CaptureError(f"No locked record for {trip_id}")
    return json.loads(path.read_text(encoding="utf-8"))


def lawyer_packet(record: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "trip_id": record.get("trip_id"),
        "locked_at": record.get("locked_at"),
        "platform": record.get("platform"),
        "date": record.get("date"),
        "quoted_miles": record.get("quoted_miles"),
        "quoted_payout": record.get("quoted_payout"),
        "miles": record.get("miles"),
        "payout": record.get("payout"),
        "base_pay": record.get("base_pay"),
        "tip": record.get("tip"),
        "duration_sec": record.get("duration_sec"),
        "pickup_area": record.get("pickup_area"),
        "dropoff_area": record.get("dropoff_area"),
        "route_note": record.get("route_note"),
        "notes": record.get("notes"),
        "offer_sha256": (record.get("offer_screenshot") or {}).get("sha256"),
        "completion_sha256": (record.get("completion_screenshot") or {}).get("sha256"),
        "offer_captured_at": (record.get("offer_screenshot") or {}).get("captured_at"),
        "completion_captured_at": (record.get("completion_screenshot") or {}).get("captured_at"),
        "driver_confirmed": record.get("driver_confirmed"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Lock a True Miles trip record from driver-saved screenshots."
    )
    parser.add_argument("--trip-id", required=True)
    parser.add_argument("--offer", required=True, help="Original offer screenshot")
    parser.add_argument("--completion", required=True, help="Original completion screenshot")
    parser.add_argument("--platform", default="")
    parser.add_argument("--date", default="")
    parser.add_argument("--quoted-miles", type=float)
    parser.add_argument("--quoted-payout", type=float)
    parser.add_argument("--miles", type=float)
    parser.add_argument("--payout", type=float)
    parser.add_argument("--base-pay", type=float)
    parser.add_argument("--tip", type=float)
    parser.add_argument("--duration-sec", type=float)
    parser.add_argument("--pickup-area", default="")
    parser.add_argument("--dropoff-area", default="")
    parser.add_argument("--route-note", default="")
    parser.add_argument("--notes", default="")
    parser.add_argument("--records-dir", default=str(DEFAULT_RECORDS))
    parser.add_argument("--packet", help="Write a lawyer packet JSON to this path")
    parser.add_argument("--read", action="store_true", help="Read screenshots and stop for driver confirmation")
    parser.add_argument("--confirm", action="store_true", help="Confirm the numbers and lock the record")
    args = parser.parse_args()

    try:
        extracted = read_trip_screenshots(Path(args.offer), Path(args.completion))
    except OcrError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if args.read or not args.confirm:
        print(json.dumps(extracted, indent=2))
        print("Review the screenshot numbers, then rerun with --confirm to lock the record.", file=sys.stderr)
        return 0

    confirmed = {
        "platform": args.platform or extracted.get("platform"),
        "date": args.date,
        "quoted_miles": args.quoted_miles if args.quoted_miles is not None else extracted.get("quoted_miles"),
        "quoted_payout": args.quoted_payout if args.quoted_payout is not None else extracted.get("quoted_payout"),
        "miles": args.miles if args.miles is not None else extracted.get("miles"),
        "payout": args.payout if args.payout is not None else extracted.get("payout"),
        "base_pay": args.base_pay,
        "tip": args.tip,
        "duration_sec": args.duration_sec if args.duration_sec is not None else extracted.get("duration_sec"),
        "pickup_area": args.pickup_area,
        "dropoff_area": args.dropoff_area,
        "route_note": args.route_note,
        "notes": args.notes,
        "ocr": {
            "quoted_miles": extracted.get("quoted_miles"),
            "quoted_payout": extracted.get("quoted_payout"),
            "miles": extracted.get("miles"),
            "payout": extracted.get("payout"),
            "duration_sec": extracted.get("duration_sec"),
            "trip_id": extracted.get("trip_id"),
            "platform": extracted.get("platform"),
        },
    }
    mismatches = fields_match_ocr(confirmed, extracted)
    if mismatches:
        print(" ".join(mismatches), file=sys.stderr)
        return 1

    try:
        record = capture_trip(
            args.trip_id,
            Path(args.offer),
            Path(args.completion),
            confirmed,
            records_dir=Path(args.records_dir),
        )
    except CaptureError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    packet = lawyer_packet(record)
    print(json.dumps(packet, indent=2))
    if args.packet:
        Path(args.packet).write_text(json.dumps(packet, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

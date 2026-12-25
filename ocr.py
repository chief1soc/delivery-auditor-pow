import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from auditor import parse_float


MATCH_FIELDS = ("quoted_miles", "quoted_payout", "miles", "payout")


ROOT = Path(__file__).resolve().parent
OCR_SCRIPT = ROOT / "scripts" / "ocr_image.swift"
OCR_BIN = ROOT / ".tools" / "ocr_image"


class OcrError(ValueError):
    pass


def ocr_command() -> list:
    if OCR_BIN.is_file():
        return [str(OCR_BIN)]
    OCR_BIN.parent.mkdir(parents=True, exist_ok=True)
    compiled = subprocess.run(
        ["swiftc", "-O", str(OCR_SCRIPT), "-o", str(OCR_BIN)],
        check=False,
        capture_output=True,
        text=True,
    )
    if compiled.returncode == 0 and OCR_BIN.is_file():
        return [str(OCR_BIN)]
    return ["swift", str(OCR_SCRIPT)]


def read_screenshot_text(path: Path) -> str:
    if not path.is_file():
        raise OcrError(f"Screenshot not found: {path}")
    try:
        completed = subprocess.run(
            ocr_command() + [str(path)],
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        raise OcrError(f"Could not start screenshot reader: {exc}") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "screenshot reader failed").strip()
        raise OcrError(detail)
    return completed.stdout.strip()


def _first_match(patterns, text: str) -> Optional[str]:
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return match.group(1)
    return None


def parse_trip_text(text: str) -> Dict[str, Any]:
    quoted_miles = parse_float(
        _first_match(
            [r"quoted[_\s-]*miles[:\s]+([0-9]+(?:\.[0-9]+)?)", r"offer[_\s-]*miles[:\s]+([0-9]+(?:\.[0-9]+)?)"],
            text,
        )
    )
    quoted_payout = parse_float(
        _first_match(
            [r"quoted[_\s-]*pay(?:out)?[:\s]+\$?([0-9]+(?:\.[0-9]+)?)", r"offer[_\s-]*pay(?:out)?[:\s]+\$?([0-9]+(?:\.[0-9]+)?)"],
            text,
        )
    )
    miles = parse_float(
        _first_match(
            [r"(?:driven|actual|trip)[_\s-]*miles[:\s]+([0-9]+(?:\.[0-9]+)?)", r"distance[:\s]+([0-9]+(?:\.[0-9]+)?)"],
            text,
        )
    )
    payout = parse_float(
        _first_match(
            [r"(?:final|actual)[_\s-]*pay(?:out)?[:\s]+\$?([0-9]+(?:\.[0-9]+)?)", r"earnings[:\s]+\$?([0-9]+(?:\.[0-9]+)?)"],
            text,
        )
    )
    duration_sec = parse_float(_first_match([r"duration[_\s-]*sec[:\s]+([0-9]+(?:\.[0-9]+)?)"], text))
    trip_id = _first_match([r"trip[_\s-]*id[:\s]+([A-Za-z0-9._-]+)"], text)
    platform = _first_match([r"platform[:\s]+([A-Za-z0-9._-]+)"], text)
    return {
        "trip_id": trip_id or "",
        "platform": platform or "",
        "quoted_miles": quoted_miles,
        "quoted_payout": quoted_payout,
        "miles": miles,
        "payout": payout,
        "duration_sec": duration_sec,
        "raw_text": text,
    }


def numbers_match(left: Any, right: Any) -> bool:
    first = parse_float(left)
    second = parse_float(right)
    if first is None or second is None:
        return False
    return round(first, 2) == round(second, 2)


def fields_match_ocr(fields: Dict[str, Any], extracted: Dict[str, Any]) -> list:
    reasons = []
    for name in MATCH_FIELDS:
        if extracted.get(name) is None:
            reasons.append(f"Screenshot reader did not find {name}.")
        elif not numbers_match(fields.get(name), extracted.get(name)):
            reasons.append(f"Confirmed {name} does not match the screenshots.")
    return reasons


def read_trip_screenshots(offer: Path, completion: Path) -> Dict[str, Any]:
    offer_text = read_screenshot_text(offer)
    completion_text = read_screenshot_text(completion)
    offer_fields = parse_trip_text(offer_text)
    completion_fields = parse_trip_text(completion_text)
    return {
        "trip_id": offer_fields["trip_id"] or completion_fields["trip_id"],
        "platform": offer_fields["platform"] or completion_fields["platform"],
        "quoted_miles": offer_fields["quoted_miles"] or completion_fields["quoted_miles"],
        "quoted_payout": offer_fields["quoted_payout"] or completion_fields["quoted_payout"],
        "miles": completion_fields["miles"] or offer_fields["miles"],
        "payout": completion_fields["payout"] or offer_fields["payout"],
        "duration_sec": completion_fields["duration_sec"] or offer_fields["duration_sec"],
        "offer_text": offer_text,
        "completion_text": completion_text,
        "needs_confirmation": True,
    }


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: python3 ocr.py <offer.png> <completion.png>", file=sys.stderr)
        return 2
    try:
        result = read_trip_screenshots(Path(sys.argv[1]), Path(sys.argv[2]))
    except OcrError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

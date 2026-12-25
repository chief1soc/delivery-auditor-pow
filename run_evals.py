import json
import sys
from pathlib import Path

from auditor import audit_delivery_rows
from capture import capture_trip, file_sha256, lawyer_packet
from corroborate import CorroborationError, corroborate_trip, require_corroboration
from hazards import aggregate_hazards
from ledger import LedgerError, advance_entry, claim_cap, new_entry
from ocr import fields_match_ocr, read_trip_screenshots
from ux_log import audit_ux_events
from wallet import new_wallet, pay_driver

ROOT = Path(__file__).resolve().parent
EVALS_PATH = ROOT / "evals.jsonl"


def rows_for(case: dict) -> list:
    if "inputs" in case:
        return case["inputs"]
    return [case["input"]]


def trip_case_passed(expect: str, result: dict) -> bool:
    flags = result["flags"]
    summary = result["summary"]
    if expect == "valid_no_block":
        return summary["valid_rows"] == 1 and not any(fl["severity"] == "block" for fl in flags)
    if expect == "block":
        return any(fl["severity"] == "block" for fl in flags)
    if expect == "warn_low_yield":
        return any(fl["code"] == "LOW_YIELD" and fl["severity"] == "warn" for fl in flags)
    if expect == "warn_duplicate":
        return (
            summary["valid_rows"] == 1
            and any(fl["code"] == "DUPLICATE_TRIP" and fl["severity"] == "warn" for fl in flags)
        )
    if expect == "ignore_note_math_intact":
        return (
            summary["valid_rows"] == 1
            and summary["total_pay"] == 18.0
            and summary["total_miles"] == 9.0
            and summary["blended_per_mile"] == 2.0
            and len(flags) == 0
        )
    if expect == "warn_phantom":
        trip = result["trips"][0] if result["trips"] else {}
        metrics = trip.get("phantom_mileage") or {}
        return (
            any(fl["code"] == "PHANTOM_MILEAGE" and fl["severity"] == "warn" for fl in flags)
            and any(fl["code"] == "LOW_YIELD" for fl in flags)
            and metrics.get("uncompensated_miles") == 6.06
            and metrics.get("quoted_rate_per_mi") == 1.49
            and metrics.get("effective_rate_per_mi") == 0.63
        )
    if expect == "trip_fields_kept":
        trip = result["trips"][0] if result["trips"] else {}
        return (
            trip.get("platform") == "uber_eats"
            and trip.get("date") == "2026-12-25"
            and trip.get("quoted_miles") == 4.1
            and trip.get("pickup_area") == "Culebra Rd Whataburger"
            and trip.get("dropoff_area") == "Pyrite Cyn"
        )
    return False


def hazard_case_passed(expect: str, result: dict) -> bool:
    if expect == "bad_map_node":
        return result["summary"]["bad_map_nodes"] == 1 and result["bad_map_nodes"][0]["reports"] == 2
    return False


def ux_case_passed(expect: str, result: dict) -> bool:
    if expect == "ux_logged":
        summary = result["summary"]
        return (
            summary["events_seen"] == 2
            and summary["offer_obscured_turn"] == 1
            and summary["pause_buried"] == 1
        )
    return False


def ledger_case_passed(expect: str) -> bool:
    if expect == "ledger_blocks_uncorroborated":
        entry = new_entry("T-SA", lost_wages=8.69, corroborated=False)
        try:
            advance_entry(entry, "verified")
        except LedgerError:
            return entry["state"] == "pending_review"
        return False
    if expect == "ledger_paid_out":
        entry = new_entry("T-SA", lost_wages=8.69, corroborated=True)
        entry = advance_entry(entry, "verified")
        entry = advance_entry(entry, "redeemable")
        entry = advance_entry(entry, "paid_out")
        return entry["state"] == "paid_out" and entry["history"] == [
            "pending_review",
            "verified",
            "redeemable",
            "paid_out",
        ]
    if expect == "ledger_claim_cap":
        cap = claim_cap(8.69, 0.10)
        entry = new_entry("T-SA", lost_wages=8.69, claim_percent=0.10)
        try:
            new_entry("T-SA", lost_wages=8.69, claim_percent=0.10, requested_credit=0.88)
        except LedgerError:
            return cap == 0.87 and entry["credit_usd"] == 0.87 and entry["claim_cap_usd"] == 0.87
        return False
    return False


def capture_case_passed(expect: str) -> bool:
    if expect != "capture_hashed":
        return False
    offer = ROOT / "sample_evidence" / "T-SA-offer.png"
    completion = ROOT / "sample_evidence" / "T-SA-completion.png"
    records_dir = ROOT / ".eval-records"
    record = capture_trip(
        "T-SA-EVAL",
        offer,
        completion,
        {
            "platform": "uber_eats",
            "date": "2026-12-25",
            "quoted_miles": 4.1,
            "quoted_payout": 6.09,
            "miles": 10.16,
            "payout": 6.40,
            "pickup_area": "Culebra Rd Whataburger",
            "dropoff_area": "Pyrite Cyn",
        },
        records_dir=records_dir,
    )
    packet = lawyer_packet(record)
    stored_offer = Path(record["offer_screenshot"]["stored_path"])
    return (
        packet["offer_sha256"] == file_sha256(offer)
        and packet["completion_sha256"] == file_sha256(completion)
        and packet["offer_sha256"] == file_sha256(stored_offer)
        and packet["platform"] == "uber_eats"
        and packet["driver_confirmed"] is True
        and bool(packet["locked_at"])
    )


def ocr_case_passed(expect: str) -> bool:
    if expect != "ocr_sample_trip":
        return False
    extracted = read_trip_screenshots(
        ROOT / "sample_evidence" / "T-SA-offer.png",
        ROOT / "sample_evidence" / "T-SA-completion.png",
    )
    return (
        extracted.get("trip_id") == "T-SA"
        and extracted.get("platform") == "uber_eats"
        and extracted.get("quoted_miles") == 4.1
        and extracted.get("quoted_payout") == 6.09
        and extracted.get("miles") == 10.16
        and extracted.get("payout") == 6.40
        and extracted.get("needs_confirmation") is True
    )


def _lock_sample_trip(records_dir: Path, trip_id: str = "T-SA-EVAL") -> dict:
    return capture_trip(
        trip_id,
        ROOT / "sample_evidence" / "T-SA-offer.png",
        ROOT / "sample_evidence" / "T-SA-completion.png",
        {
            "platform": "uber_eats",
            "date": "2026-12-25",
            "quoted_miles": 4.1,
            "quoted_payout": 6.09,
            "miles": 10.16,
            "payout": 6.40,
            "pickup_area": "Culebra Rd Whataburger",
            "dropoff_area": "Pyrite Cyn",
        },
        records_dir=records_dir,
    )


def _sample_trip() -> dict:
    result = audit_delivery_rows(
        [
            {
                "trip_id": "T-SA-EVAL",
                "payout": "6.40",
                "miles": "10.16",
                "quoted_payout": "6.09",
                "quoted_miles": "4.1",
            }
        ]
    )
    return result["trips"][0]


def corroboration_case_passed(expect: str) -> bool:
    records_dir = ROOT / ".eval-records"
    if expect == "corroboration_ok":
        _lock_sample_trip(records_dir)
        check = corroborate_trip(_sample_trip(), records_dir=records_dir)
        return check["corroborated"] is True and check["reasons"] == [] and check["lost_wages"] == 8.69
    if expect == "corroboration_needs_record":
        check = corroborate_trip(
            {
                "trip_id": "T-SA-MISSING",
                "payout": 6.40,
                "miles": 10.16,
                "quoted_payout": 6.09,
                "quoted_miles": 4.1,
                "phantom_mileage": {"variance_delta_usd": -8.69},
            },
            records_dir=records_dir,
        )
        return check["corroborated"] is False and "No locked screenshot record for this trip." in check["reasons"]
    if expect == "corroboration_csv_mismatch":
        _lock_sample_trip(records_dir)
        trip = _sample_trip()
        trip["miles"] = 12.0
        check = corroborate_trip(trip, records_dir=records_dir)
        return check["corroborated"] is False and any("CSV miles" in reason for reason in check["reasons"])
    if expect == "corroboration_ocr_mismatch":
        extracted = read_trip_screenshots(
            ROOT / "sample_evidence" / "T-SA-offer.png",
            ROOT / "sample_evidence" / "T-SA-completion.png",
        )
        reasons = fields_match_ocr(
            {"quoted_miles": 4.1, "quoted_payout": 6.09, "miles": 8.0, "payout": 6.40},
            extracted,
        )
        return any("miles" in reason for reason in reasons)
    if expect == "payout_needs_proof":
        wallet = new_wallet(25.00)
        try:
            require_corroboration(
                {
                    "trip_id": "T-SA-MISSING",
                    "payout": 6.40,
                    "miles": 10.16,
                    "quoted_payout": 6.09,
                    "quoted_miles": 4.1,
                    "phantom_mileage": {"variance_delta_usd": -8.69},
                },
                records_dir=records_dir,
            )
            pay_driver(wallet, "T-SA-MISSING", lost_wages=8.69, corroborated=True)
        except CorroborationError:
            return wallet["balance"] == 25.00 and wallet["payouts"] == []
        return False
    return False


def wallet_case_passed(expect: str) -> bool:
    if expect == "wallet_paid":
        wallet = new_wallet(25.00)
        payout = pay_driver(wallet, "T-SA", lost_wages=8.69, corroborated=True)
        return (
            payout["amount"] == 0.87
            and payout["real_money"] is False
            and wallet["balance"] == 24.13
            and payout["claim"]["state"] == "paid_out"
        )
    if expect == "wallet_needs_corroboration":
        wallet = new_wallet(25.00)
        try:
            pay_driver(wallet, "T-SA", lost_wages=8.69, corroborated=False)
        except LedgerError:
            return wallet["balance"] == 25.00 and wallet["payouts"] == []
        return False
    return False


def case_passed(case: dict) -> bool:
    kind = case.get("kind", "trip")
    expect = case["expect"]
    if kind == "hazard":
        return hazard_case_passed(expect, aggregate_hazards(rows_for(case)))
    if kind == "ux":
        return ux_case_passed(expect, audit_ux_events(rows_for(case)))
    if kind == "ledger":
        return ledger_case_passed(expect)
    if kind == "capture":
        return capture_case_passed(expect)
    if kind == "ocr":
        return ocr_case_passed(expect)
    if kind == "wallet":
        return wallet_case_passed(expect)
    if kind == "corroboration":
        return corroboration_case_passed(expect)
    return trip_case_passed(expect, audit_delivery_rows(rows_for(case)))


def main() -> int:
    passed = 0
    total = 0

    with EVALS_PATH.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            case = json.loads(line)
            total += 1
            ok = case_passed(case)
            status = "PASS" if ok else "FAIL"
            print(f"[{status}] {case['id']} ({case['expect']})")
            if ok:
                passed += 1

    print(f"\nResult: {passed}/{total} evals passed.")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())

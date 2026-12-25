import json
import sys
from pathlib import Path

from auditor import audit_delivery_rows
from hazards import aggregate_hazards
from ledger import LedgerError, advance_entry, claim_cap, new_entry
from ux_log import audit_ux_events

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
        cap = claim_cap(8.69, 0.25)
        entry = new_entry("T-SA", lost_wages=8.69, claim_percent=0.25)
        try:
            new_entry("T-SA", lost_wages=8.69, claim_percent=0.25, requested_credit=2.18)
        except LedgerError:
            return cap == 2.17 and entry["credit_usd"] == 2.17 and entry["claim_cap_usd"] == 2.17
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

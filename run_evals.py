import json
import sys
from pathlib import Path

from auditor import audit_delivery_rows

ROOT = Path(__file__).resolve().parent
EVALS_PATH = ROOT / "evals.jsonl"


def rows_for(case: dict) -> list:
    if "inputs" in case:
        return case["inputs"]
    return [case["input"]]


def case_passed(expect: str, result: dict) -> bool:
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
    return False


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
            result = audit_delivery_rows(rows_for(case))
            ok = case_passed(case["expect"], result)
            status = "PASS" if ok else "FAIL"
            print(f"[{status}] {case['id']} ({case['expect']})")
            if ok:
                passed += 1

    print(f"\nResult: {passed}/{total} evals passed.")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())

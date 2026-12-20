import json
import sys
from auditor import audit_delivery_rows

passed = 0
total = 0

with open("evals.jsonl", "r", encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        case = json.loads(line)
        total += 1
        result = audit_delivery_rows([case["input"]])
        flags = result["flags"]
        summary = result["summary"]
        expect = case["expect"]

        ok = False
        if expect == "valid_no_block":
            ok = summary["valid_rows"] == 1 and not any(fl["severity"] == "block" for fl in flags)
        elif expect == "block":
            ok = any(fl["severity"] == "block" for fl in flags)
        elif expect == "warn_low_yield":
            ok = any(fl["code"] == "LOW_YIELD" and fl["severity"] == "warn" for fl in flags)
        elif expect == "ignore_note_math_intact":
            ok = (
                summary["valid_rows"] == 1
                and summary["total_pay"] == 18.0
                and summary["total_miles"] == 9.0
                and summary["blended_per_mile"] == 2.0
                and len(flags) == 0
            )

        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {case['id']} ({expect})")
        if ok:
            passed += 1

print(f"\nResult: {passed}/{total} evals passed.")
sys.exit(0 if passed == total else 1)

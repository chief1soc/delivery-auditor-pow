import csv
from collections import Counter
from typing import Any, Dict, Iterable, List


KNOWN_EVENTS = {
    "offer_obscured_turn",
    "pause_buried",
    "other",
}


def audit_ux_events(rows: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    events: List[Dict[str, Any]] = []
    counts: Counter = Counter()

    for idx, raw in enumerate(rows, start=1):
        row = {str(k).strip().lower(): v for k, v in raw.items() if k is not None}
        event_type = str(row.get("event_type") or row.get("event") or "other").strip().lower()
        if event_type not in KNOWN_EVENTS:
            event_type = "other"
        counts[event_type] += 1
        events.append(
            {
                "row_index": idx,
                "event_type": event_type,
                "platform": str(row.get("platform") or "").strip(),
                "trip_id": str(row.get("trip_id") or "").strip(),
                "notes": str(row.get("notes") or "").strip(),
            }
        )

    return {
        "summary": {
            "events_seen": len(events),
            "offer_obscured_turn": counts.get("offer_obscured_turn", 0),
            "pause_buried": counts.get("pause_buried", 0),
            "other": counts.get("other", 0),
        },
        "events": events,
    }


def load_ux_csv(path: str) -> List[Dict[str, Any]]:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))

import csv
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Tuple

from auditor import parse_float


HAZARD_REPEAT_THRESHOLD = 2


def _cluster_key(row: Dict[str, Any]) -> Tuple[str, str]:
    zone = str(row.get("zone_id") or row.get("zone") or "").strip().lower()
    segment = str(row.get("segment") or row.get("road") or "").strip().lower()
    geohash = str(row.get("geohash") or "").strip().lower()
    place = segment or geohash or "unknown-segment"
    return zone or "unknown-zone", place


def aggregate_hazards(
    rows: Iterable[Dict[str, Any]],
    repeat_threshold: int = HAZARD_REPEAT_THRESHOLD,
) -> Dict[str, Any]:
    clusters: Dict[Tuple[str, str], Dict[str, Any]] = {}
    events_seen = 0

    for raw in rows:
        row = {str(k).strip().lower(): v for k, v in raw.items() if k is not None}
        events_seen += 1
        key = _cluster_key(row)
        cluster = clusters.get(key)
        if cluster is None:
            cluster = {
                "zone_id": key[0],
                "segment": key[1],
                "reports": 0,
                "tags": defaultdict(int),
                "u_turn_or_reversal_count": 0,
            }
            clusters[key] = cluster
        cluster["reports"] += 1
        tag = str(row.get("tag") or row.get("hazard") or "unspecified").strip().lower()
        cluster["tags"][tag] += 1
        reversals = parse_float(row.get("u_turn_or_reversal_count") or row.get("reversals") or 0)
        if reversals is not None and reversals > 0:
            cluster["u_turn_or_reversal_count"] += int(reversals)

    bad_nodes: List[Dict[str, Any]] = []
    summarized: List[Dict[str, Any]] = []
    for cluster in clusters.values():
        item = {
            "zone_id": cluster["zone_id"],
            "segment": cluster["segment"],
            "reports": cluster["reports"],
            "tags": dict(cluster["tags"]),
            "u_turn_or_reversal_count": cluster["u_turn_or_reversal_count"],
            "bad_map_node": cluster["reports"] >= repeat_threshold
            or cluster["u_turn_or_reversal_count"] >= repeat_threshold,
        }
        summarized.append(item)
        if item["bad_map_node"]:
            bad_nodes.append(item)

    summarized.sort(key=lambda item: (-item["reports"], item["zone_id"], item["segment"]))
    return {
        "summary": {
            "events_seen": events_seen,
            "clusters": len(summarized),
            "bad_map_nodes": len(bad_nodes),
        },
        "clusters": summarized,
        "bad_map_nodes": bad_nodes,
    }


def load_hazard_csv(path: str) -> List[Dict[str, Any]]:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))

from typing import Any, Dict, List, Optional, Tuple


STATES = ("pending_review", "verified", "redeemable", "paid_out")
ALLOWED_TRANSITIONS = {
    "pending_review": {"verified"},
    "verified": {"redeemable"},
    "redeemable": {"paid_out"},
    "paid_out": set(),
}
DEFAULT_DAILY_CAP = 5
DEFAULT_WEEKLY_CAP = 20
DEFAULT_CASH_OUT_MIN = 15.0
DEFAULT_CLAIM_PERCENT = 0.10


class LedgerError(ValueError):
    pass


def lost_wages_from_trip(trip: Dict[str, Any]) -> float:
    metrics = trip.get("phantom_mileage") or {}
    variance = metrics.get("variance_delta_usd")
    if variance is None:
        return 0.0
    return round(max(0.0, -float(variance)), 2)


def claim_cap(lost_wages: float, claim_percent: float = DEFAULT_CLAIM_PERCENT) -> float:
    if claim_percent <= 0 or claim_percent > 1:
        raise LedgerError("Claim percent must be between 0 and 1.")
    if lost_wages <= 0:
        return 0.0
    return round(float(lost_wages) * float(claim_percent), 2)


def new_entry(
    trip_id: str,
    lost_wages: float,
    claim_percent: float = DEFAULT_CLAIM_PERCENT,
    requested_credit: Optional[float] = None,
    corroborated: bool = False,
) -> Dict[str, Any]:
    trip_id = str(trip_id).strip()
    if not trip_id:
        raise LedgerError("Ledger entries need a trip_id.")
    lost_wages = round(float(lost_wages), 2)
    cap = claim_cap(lost_wages, claim_percent)
    if cap <= 0:
        raise LedgerError("A claim needs lost wages above zero.")
    credit = cap if requested_credit is None else round(float(requested_credit), 2)
    if credit <= 0:
        raise LedgerError("Credit must be positive.")
    if credit > cap:
        raise LedgerError(
            f"Claim ${credit:.2f} exceeds the {claim_percent:.0%} lost-wage cap of ${cap:.2f}."
        )
    return {
        "trip_id": trip_id,
        "lost_wages": lost_wages,
        "claim_percent": claim_percent,
        "claim_cap_usd": cap,
        "credit_usd": credit,
        "corroborated": bool(corroborated),
        "state": "pending_review",
        "history": ["pending_review"],
    }


def claims_from_trips(
    trips: List[Dict[str, Any]],
    claim_percent: float = DEFAULT_CLAIM_PERCENT,
) -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []
    for trip in trips:
        lost = lost_wages_from_trip(trip)
        if lost <= 0:
            continue
        trip_id = str(trip.get("trip_id") or f"row-{trip.get('row_index')}").strip()
        entries.append(new_entry(trip_id, lost_wages=lost, claim_percent=claim_percent))
    return entries


def advance_entry(
    entry: Dict[str, Any],
    next_state: str,
    daily_count: int = 0,
    weekly_count: int = 0,
    daily_cap: int = DEFAULT_DAILY_CAP,
    weekly_cap: int = DEFAULT_WEEKLY_CAP,
) -> Dict[str, Any]:
    current = entry.get("state")
    if current not in ALLOWED_TRANSITIONS:
        raise LedgerError(f"Unknown ledger state: {current}")
    if next_state not in STATES:
        raise LedgerError(f"Unknown ledger state: {next_state}")
    if next_state not in ALLOWED_TRANSITIONS[current]:
        raise LedgerError(f"Cannot move from {current} to {next_state}.")
    if next_state == "verified":
        if not entry.get("corroborated"):
            raise LedgerError("Verification needs corroboration.")
        if daily_count >= daily_cap:
            raise LedgerError("Daily corroboration cap reached.")
        if weekly_count >= weekly_cap:
            raise LedgerError("Weekly corroboration cap reached.")
    updated = dict(entry)
    updated["state"] = next_state
    updated["history"] = list(entry.get("history") or []) + [next_state]
    return updated


def redeemable_total(entries: List[Dict[str, Any]]) -> float:
    return round(
        sum(float(item.get("credit_usd") or 0) for item in entries if item.get("state") == "redeemable"),
        2,
    )


def can_cash_out(entries: List[Dict[str, Any]], minimum: float = DEFAULT_CASH_OUT_MIN) -> bool:
    return redeemable_total(entries) >= minimum


def export_packet(
    trips: List[Dict[str, Any]],
    flags: List[Dict[str, Any]],
    hazards: Optional[Dict[str, Any]] = None,
    ux: Optional[Dict[str, Any]] = None,
    ledger_entries: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    safe_trips = []
    for trip in trips:
        safe_trips.append(
            {
                "trip_id": trip.get("trip_id"),
                "date": trip.get("date"),
                "platform": trip.get("platform"),
                "payout": trip.get("payout"),
                "miles": trip.get("miles"),
                "quoted_payout": trip.get("quoted_payout"),
                "quoted_miles": trip.get("quoted_miles"),
                "base_pay": trip.get("base_pay"),
                "tip": trip.get("tip"),
                "duration_sec": trip.get("duration_sec"),
                "pickup_area": trip.get("pickup_area"),
                "dropoff_area": trip.get("dropoff_area"),
                "route_note": trip.get("route_note"),
                "rate_per_mi": trip.get("rate_per_mi"),
                "phantom_mileage": trip.get("phantom_mileage"),
            }
        )
    return {
        "trips": safe_trips,
        "flags": flags,
        "hazards": hazards or {},
        "ux": ux or {},
        "ledger": ledger_entries or [],
    }


def transition_path(start: str = "pending_review") -> Tuple[str, ...]:
    path = [start]
    current = start
    while ALLOWED_TRANSITIONS.get(current):
        current = next(iter(ALLOWED_TRANSITIONS[current]))
        path.append(current)
    return tuple(path)

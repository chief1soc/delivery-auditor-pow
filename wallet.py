import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from ledger import DEFAULT_CLAIM_PERCENT, LedgerError, advance_entry, claim_cap, new_entry


ROOT = Path(__file__).resolve().parent
DEFAULT_WALLET = ROOT / "records" / "wallet.json"
SAMPLE_STARTING_BALANCE = 25.00


class WalletError(ValueError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def new_wallet(balance: float = SAMPLE_STARTING_BALANCE) -> Dict[str, Any]:
    if balance < 0:
        raise WalletError("Wallet balance cannot be negative.")
    return {
        "proof_of_work": True,
        "real_money": False,
        "currency": "USD_SAMPLE",
        "balance": round(float(balance), 2),
        "payouts": [],
        "updated_at": utc_now(),
    }


def load_wallet(path: Path = DEFAULT_WALLET) -> Dict[str, Any]:
    if not path.is_file():
        wallet = new_wallet()
        save_wallet(wallet, path)
        return wallet
    return json.loads(path.read_text(encoding="utf-8"))


def save_wallet(wallet: Dict[str, Any], path: Path = DEFAULT_WALLET) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    wallet["updated_at"] = utc_now()
    path.write_text(json.dumps(wallet, indent=2) + "\n", encoding="utf-8")


def pay_driver(
    wallet: Dict[str, Any],
    trip_id: str,
    lost_wages: float,
    corroborated: bool,
    claim_percent: float = DEFAULT_CLAIM_PERCENT,
    requested_credit: Optional[float] = None,
) -> Dict[str, Any]:
    if wallet.get("real_money"):
        raise WalletError("This proof-of-work wallet cannot move real money.")
    entry = new_entry(
        trip_id,
        lost_wages=lost_wages,
        claim_percent=claim_percent,
        requested_credit=requested_credit,
        corroborated=corroborated,
    )
    entry = advance_entry(entry, "verified")
    entry = advance_entry(entry, "redeemable")
    amount = float(entry["credit_usd"])
    cap = claim_cap(lost_wages, claim_percent)
    if amount > cap:
        raise LedgerError("Payout exceeds the lost-wage cap.")
    balance = round(float(wallet.get("balance") or 0), 2)
    if amount > balance:
        raise WalletError(f"Sample wallet balance ${balance:.2f} cannot pay ${amount:.2f}.")
    entry = advance_entry(entry, "paid_out")
    payout = {
        "trip_id": trip_id,
        "amount": amount,
        "paid_at": utc_now(),
        "proof_of_work": True,
        "real_money": False,
        "claim": entry,
    }
    wallet["balance"] = round(balance - amount, 2)
    payouts: List[Dict[str, Any]] = list(wallet.get("payouts") or [])
    payouts.append(payout)
    wallet["payouts"] = payouts
    wallet["updated_at"] = utc_now()
    return payout

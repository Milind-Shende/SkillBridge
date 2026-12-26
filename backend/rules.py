"""Pure business rules: no web or storage code here, so they are easy to test."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

TRADES = ["Fitter", "Electrician"]
APP_STATUSES = ["Submitted", "Under review", "Shortlisted", "Rejected", "Offered"]
LISTING_STATES = ["draft", "pending_review", "live", "returned", "closed"]
IST = timezone(timedelta(hours=5, minutes=30))
BADGE = "Verified in demo"


def now_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def today() -> date:
    return datetime.now(IST).date()


def parse_date(s: str) -> date:
    return date.fromisoformat(s)


def next_id(rows: list[dict], prefix: str, width: int = 3) -> str:
    nums = [int(r["id"].split("-")[-1]) for r in rows if r["id"].startswith(prefix + "-")]
    return f"{prefix}-{(max(nums) + 1 if nums else 1):0{width}d}"


def employer_verified(employer: dict | None) -> bool:
    return bool(employer) and employer["status"] == "verified"


def unavailable_reason(listing: dict, employer: dict | None) -> str | None:
    """Why a candidate cannot see/apply to this listing (None = open)."""
    if listing["status"] == "closed":
        return "This opening is closed."
    if listing["status"] != "live":
        return "This opening is not published."
    if parse_date(listing["deadline"]) < today():
        return "The application deadline has passed (expired)."
    if not employer_verified(employer):
        return "The employer is not verified."
    return None


def check_eligibility(listing: dict, candidate: dict, verification: dict | None) -> dict:
    reasons = []
    if candidate.get("trade") != listing["trade"]:
        reasons.append(f"This opening is for {listing['trade']}; your trade is {candidate.get('trade') or 'not set'}.")
    age = candidate.get("age")
    if age is None:
        reasons.append("Add your age to your profile.")
    else:
        if listing.get("min_age") and age < listing["min_age"]:
            reasons.append(f"Minimum age is {listing['min_age']}.")
        if listing.get("max_age") and age > listing["max_age"]:
            reasons.append(f"Maximum age is {listing['max_age']}.")
    if not verification or verification["status"] != "verified":
        reasons.append("Complete the simulated profile check (ITI certificate) before applying.")
    return {"eligible": not reasons, "reasons": reasons}


def find_duplicates(listing: dict, all_listings: list[dict]) -> list[str]:
    """Likely duplicates: same employer + trade + worksite + intake, still in play."""
    key = (
        listing["employer_id"],
        listing["trade"],
        listing["worksite"].strip().lower(),
        listing["intake"],
    )
    out = []
    for o in all_listings:
        if o["id"] == listing["id"] or o["status"] in ("closed", "draft"):
            continue
        if (o["employer_id"], o["trade"], o["worksite"].strip().lower(), o["intake"]) == key:
            out.append(o["id"])
    return out

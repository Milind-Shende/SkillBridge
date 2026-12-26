"""SkillBridge FastAPI backend. Role permissions are enforced HERE, not in the UI."""
from __future__ import annotations

from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from pydantic import BaseModel, Field

from . import rules, seed
from .rules import APP_STATUSES, BADGE, TRADES, now_iso, parse_date, today
from .security import make_token, read_token, verify_password
from .storage import Database, StorageError, make_store

app = FastAPI(title="SkillBridge API", version="1.0")
db = Database(make_store(), seed.build_seed)


# ---------------------------------------------------------------- helpers
def err(status: int, msg: str, **extra):
    raise HTTPException(status, detail={"message": msg, **extra} if extra else msg)


def find(rows: list[dict], id_: str, key: str = "id") -> Optional[dict]:
    return next((r for r in rows if r[key] == id_), None)


def user_from_token(authorization: Optional[str], data: dict) -> Optional[dict]:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    uid = read_token(authorization[7:])
    return find(data["profiles"], uid) if uid else None


def current_user(authorization: Optional[str] = Header(None)) -> dict:
    u = user_from_token(authorization, db.read())
    if not u:
        err(401, "Please sign in.")
    return u


def optional_user(authorization: Optional[str] = Header(None)) -> Optional[dict]:
    return user_from_token(authorization, db.read())


def role_required(*roles: str):
    def dep(u: dict = Depends(current_user)) -> dict:
        if u["role"] not in roles:
            err(403, f"Only {', '.join(roles)} accounts can do this.")
        return u

    return dep


def public_user(u: dict) -> dict:
    return {k: v for k, v in u.items() if k not in ("password_hash", "salt")}


def listing_view(l: dict, data: dict, candidate: Optional[dict] = None) -> dict:
    emp = find(data["employers"], l["employer_id"])
    v = {
        **l,
        "employer_name": emp["name"] if emp else "?",
        "employer_badge": BADGE if rules.employer_verified(emp) else None,
    }
    if candidate:
        ver = find(data["candidate_verifications"], candidate["id"], "candidate_id")
        v["eligibility_check"] = rules.check_eligibility(l, candidate, ver)
        existing = next((a for a in data["applications"]
                         if a["listing_id"] == l["id"] and a["candidate_id"] == candidate["id"]), None)
        v["my_application_id"] = existing["id"] if existing else None
    return v


def log_event(data: dict, type_: str, **meta):
    data["events"].append({"id": rules.next_id(data["events"], "EV", 5), "type": type_, "at": now_iso(), **meta})


def employer_of(u: dict, data: dict) -> dict:
    emp = find(data["employers"], u.get("employer_id", ""))
    if not emp:
        err(404, "Employer profile not found.")
    return emp


def own_listing(listing_id: str, u: dict, data: dict) -> dict:
    l = find(data["listings"], listing_id)
    if not l:
        err(404, "Listing not found.")
    if l["employer_id"] != u.get("employer_id"):
        err(403, "This opening belongs to another employer.")
    return l


# ---------------------------------------------------------------- models
class Login(BaseModel):
    email: str
    password: str


class ListingIn(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    trade: str
    worksite: str = Field(min_length=3)
    location: str = "Peenya"
    stipend: int = Field(gt=0, description="Monthly stipend in INR")
    seats: int = Field(ge=1, le=100)
    deadline: str  # YYYY-MM-DD
    intake: str = "2027-01"  # YYYY-MM
    eligibility: str = ""
    min_age: Optional[int] = Field(None, ge=14, le=60)
    max_age: Optional[int] = Field(None, ge=14, le=60)


class CandidateProfileIn(BaseModel):
    trade: str
    area: str = Field(min_length=2)
    age: int = Field(ge=14, le=60)


class EmployerProfileIn(BaseModel):
    name: str = Field(min_length=3)
    area: str
    about: str = ""


class ApplyIn(BaseModel):
    listing_id: str
    confirmed: bool = False


class StatusIn(BaseModel):
    status: str
    note: str = ""


class DecisionIn(BaseModel):
    decision: str  # approve | return
    reason: str = ""
    duplicate_reviewed: bool = False


class ReasonIn(BaseModel):
    reason: str = ""


class DuplicateIn(BaseModel):
    duplicate_of: str
    reason: str = ""


def validate_listing(body: ListingIn):
    if body.trade not in TRADES:
        err(422, f"Trade must be one of {TRADES}.")
    try:
        parse_date(body.deadline)
    except ValueError:
        err(422, "Deadline must be a date in YYYY-MM-DD format.")
    if body.min_age and body.max_age and body.min_age > body.max_age:
        err(422, "Minimum age cannot exceed maximum age.")


# ---------------------------------------------------------------- public
@app.get("/health")
def health():
    return {"ok": True}


@app.exception_handler(StorageError)
def storage_error(_, exc: StorageError):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=503, content={"detail": f"Storage problem: {exc}"})


@app.post("/auth/login")
def login(body: Login):
    data = db.read()
    u = next((p for p in data["profiles"] if p["email"].lower() == body.email.strip().lower()), None)
    if not u or not verify_password(body.password, u["salt"], u["password_hash"]):
        err(401, "Email or password is incorrect.")
    return {"token": make_token(u["id"]), "user": public_user(u)}


@app.get("/auth/me")
def me(u: dict = Depends(current_user)):
    return public_user(u)


@app.get("/listings")
def search_listings(
    trade: Optional[str] = None,
    location: Optional[str] = None,
    q: Optional[str] = None,
    eligible_only: bool = False,
    track: bool = False,
    u: Optional[dict] = Depends(optional_user),
):
    """Only approved, active, unexpired listings from verified employers are ever returned."""
    data = db.read()
    cand = u if u and u["role"] == "candidate" else None
    items = []
    for l in data["listings"]:
        if rules.unavailable_reason(l, find(data["employers"], l["employer_id"])):
            continue
        if trade and l["trade"] != trade:
            continue
        hay = f"{l['location']} {l['worksite']}".lower()
        if location and location.strip().lower() not in hay:
            continue
        if q and q.strip().lower() not in f"{l['title']} {l['eligibility']}".lower():
            continue
        items.append(listing_view(l, data, cand))
    if eligible_only and cand:
        items = [i for i in items if i["eligibility_check"]["eligible"]]
    items.sort(key=lambda i: i["deadline"])
    if track and cand:
        eligible_n = sum(1 for i in items if i["eligibility_check"]["eligible"])
        db.transact(lambda d: log_event(d, "search", candidate_id=cand["id"], trade=trade,
                                        location=location, results=len(items), eligible=eligible_n),
                    "SkillBridge: log search")
    msg = None if items else "No openings match these filters. Try another trade or a wider location."
    return {"items": items, "count": len(items), "message": msg}


@app.get("/listings/{listing_id}")
def listing_detail(listing_id: str, u: Optional[dict] = Depends(optional_user)):
    data = db.read()
    l = find(data["listings"], listing_id)
    if not l:
        err(404, "Listing not found.")
    reason = rules.unavailable_reason(l, find(data["employers"], l["employer_id"]))
    if reason:
        err(404, reason)  # hidden from candidates: not live, expired or closed
    return listing_view(l, data, u if u and u["role"] == "candidate" else None)


# ---------------------------------------------------------------- candidate
@app.get("/candidate/profile")
def candidate_profile(u: dict = Depends(role_required("candidate"))):
    data = db.read()
    return {"profile": public_user(u), "verification": find(data["candidate_verifications"], u["id"], "candidate_id")}


@app.put("/candidate/profile")
def update_candidate_profile(body: CandidateProfileIn, u: dict = Depends(role_required("candidate"))):
    if body.trade not in TRADES:
        err(422, f"Trade must be one of {TRADES}.")

    def tx(d):
        p = find(d["profiles"], u["id"])
        p.update(trade=body.trade, area=body.area, age=body.age)
        # changing trade invalidates the simulated ITI check
        ver = find(d["candidate_verifications"], u["id"], "candidate_id")
        if ver and u.get("trade") != body.trade:
            ver.update(status="pending", checked_at=None, note="Trade changed - please repeat the check")
        return public_user(p)

    return db.transact(tx, f"SkillBridge: profile {u['id']}")


@app.post("/candidate/verify")
def simulated_profile_check(u: dict = Depends(role_required("candidate"))):
    """Simulated ITI certificate check. Always passes in the demo."""
    def tx(d):
        ver = find(d["candidate_verifications"], u["id"], "candidate_id")
        rec = {"candidate_id": u["id"], "status": "verified", "checked_at": now_iso(),
               "note": f"{BADGE}: simulated ITI certificate check"}
        if ver:
            ver.update(rec)
        else:
            d["candidate_verifications"].append(rec)
        return rec

    return db.transact(tx, f"SkillBridge: verify {u['id']}")


@app.get("/candidate/apply-preview/{listing_id}")
def apply_preview(listing_id: str, u: dict = Depends(role_required("candidate"))):
    """What the employer will see if this candidate applies."""
    data = db.read()
    l = find(data["listings"], listing_id)
    if not l:
        err(404, "Listing not found.")
    ver = find(data["candidate_verifications"], u["id"], "candidate_id")
    return {
        "shared_with_employer": {"name": u["name"], "trade": u["trade"], "area": u["area"], "age": u["age"],
                                 "profile_check": BADGE if ver and ver["status"] == "verified" else "Not completed"},
        "eligibility": rules.check_eligibility(l, u, ver),
    }


@app.post("/applications", status_code=201)
def apply(body: ApplyIn, u: dict = Depends(role_required("candidate"))):
    if not body.confirmed:
        err(400, "Please confirm the profile details you are sharing before submitting.")

    def tx(d):
        l = find(d["listings"], body.listing_id)
        if not l:
            err(404, "Listing not found.")
        reason = rules.unavailable_reason(l, find(d["employers"], l["employer_id"]))
        if reason:
            err(409, reason, code="listing_unavailable")
        profile = find(d["profiles"], u["id"])
        elig = rules.check_eligibility(l, profile, find(d["candidate_verifications"], u["id"], "candidate_id"))
        if not elig["eligible"]:
            err(422, "You are not eligible for this opening.", code="not_eligible", reasons=elig["reasons"])
        existing = next((a for a in d["applications"] if a["listing_id"] == l["id"] and a["candidate_id"] == u["id"]), None)
        if existing:
            err(409, "You have already applied to this opening.", code="duplicate_application", application_id=existing["id"])
        ts = now_iso()
        app_ = {"id": rules.next_id(d["applications"], "A"), "listing_id": l["id"], "candidate_id": u["id"],
                "status": "Submitted", "submitted_at": ts, "updated_at": ts}
        d["applications"].append(app_)
        d["status_history"].append({"id": rules.next_id(d["status_history"], "H"), "application_id": app_["id"],
                                    "from_status": None, "to_status": "Submitted", "changed_by": u["id"],
                                    "changed_at": ts, "note": ""})
        log_event(d, "application_submitted", candidate_id=u["id"], listing_id=l["id"], application_id=app_["id"])
        return app_

    return db.transact(tx, f"SkillBridge: application by {u['id']}")


def application_view(a: dict, data: dict) -> dict:
    l = find(data["listings"], a["listing_id"]) or {}
    emp = find(data["employers"], l.get("employer_id", "")) or {}
    hist = sorted((h for h in data["status_history"] if h["application_id"] == a["id"]), key=lambda h: h["changed_at"])
    return {**a, "listing_title": l.get("title"), "trade": l.get("trade"), "stipend": l.get("stipend"),
            "worksite": l.get("worksite"), "employer_name": emp.get("name"), "history": hist}


@app.get("/applications/mine")
def my_applications(u: dict = Depends(role_required("candidate"))):
    data = db.read()
    apps = [application_view(a, data) for a in data["applications"] if a["candidate_id"] == u["id"]]
    return sorted(apps, key=lambda a: a["submitted_at"], reverse=True)


# ---------------------------------------------------------------- employer
@app.get("/employer/profile")
def employer_profile(u: dict = Depends(role_required("employer"))):
    return employer_of(u, db.read())


@app.put("/employer/profile")
def update_employer_profile(body: EmployerProfileIn, u: dict = Depends(role_required("employer"))):
    def tx(d):
        emp = employer_of(u, d)
        emp.update(name=body.name, area=body.area, about=body.about, status="pending",
                   moderation_note="Profile changed - awaiting moderator re-check.")
        return emp

    return db.transact(tx, f"SkillBridge: employer profile {u['employer_id']}")


@app.get("/employer/listings")
def employer_listings(u: dict = Depends(role_required("employer"))):
    data = db.read()
    out = []
    for l in data["listings"]:
        if l["employer_id"] == u["employer_id"]:
            n = sum(1 for a in data["applications"] if a["listing_id"] == l["id"])
            out.append({**l, "applicant_count": n})
    return out


@app.post("/employer/listings", status_code=201)
def create_listing(body: ListingIn, u: dict = Depends(role_required("employer"))):
    validate_listing(body)

    def tx(d):
        employer_of(u, d)
        ts = now_iso()
        l = {"id": rules.next_id(d["listings"], "L"), "employer_id": u["employer_id"], **body.model_dump(),
             "status": "draft", "moderation_note": "", "duplicate_of": [], "created_at": ts, "updated_at": ts}
        d["listings"].append(l)
        return l

    return db.transact(tx, "SkillBridge: new listing")


@app.put("/employer/listings/{listing_id}")
def edit_listing(listing_id: str, body: ListingIn, u: dict = Depends(role_required("employer"))):
    validate_listing(body)

    def tx(d):
        l = own_listing(listing_id, u, d)
        if l["status"] not in ("draft", "returned"):
            err(409, "Only draft or returned openings can be edited.")
        l.update(**body.model_dump(), updated_at=now_iso())
        return l

    return db.transact(tx, f"SkillBridge: edit {listing_id}")


@app.post("/employer/listings/{listing_id}/submit")
def submit_listing(listing_id: str, u: dict = Depends(role_required("employer"))):
    def tx(d):
        l = own_listing(listing_id, u, d)
        if l["status"] not in ("draft", "returned"):
            err(409, "Only draft or returned openings can be submitted for review.")
        if parse_date(l["deadline"]) < today():
            err(422, "The application deadline is in the past. Edit it before submitting.")
        l["duplicate_of"] = rules.find_duplicates(l, d["listings"])
        l.update(status="pending_review", moderation_note="", updated_at=now_iso())
        return l

    return db.transact(tx, f"SkillBridge: submit {listing_id}")


@app.post("/employer/listings/{listing_id}/close")
def employer_close(listing_id: str, u: dict = Depends(role_required("employer"))):
    def tx(d):
        l = own_listing(listing_id, u, d)
        l.update(status="closed", updated_at=now_iso())
        return l

    return db.transact(tx, f"SkillBridge: close {listing_id}")


@app.get("/employer/listings/{listing_id}/applications")
def listing_applications(listing_id: str, u: dict = Depends(role_required("employer"))):
    data = db.read()
    l = own_listing(listing_id, u, data)
    out = []
    for a in data["applications"]:
        if a["listing_id"] != l["id"]:
            continue
        cand = find(data["profiles"], a["candidate_id"]) or {}
        ver = find(data["candidate_verifications"], a["candidate_id"], "candidate_id")
        out.append({**application_view(a, data),
                    "candidate": {"id": cand.get("id"), "name": cand.get("name"), "trade": cand.get("trade"),
                                  "area": cand.get("area"), "age": cand.get("age"),
                                  "profile_check": BADGE if ver and ver["status"] == "verified" else "Not completed"},
                    "meets_criteria": rules.check_eligibility(l, cand, ver)["eligible"]})
    return out


@app.patch("/applications/{application_id}/status")
def update_status(application_id: str, body: StatusIn, u: dict = Depends(role_required("employer"))):
    if body.status not in APP_STATUSES:
        err(422, f"Status must be one of {APP_STATUSES}.")

    def tx(d):
        a = find(d["applications"], application_id)
        if not a:
            err(404, "Application not found.")
        own_listing(a["listing_id"], u, d)  # 403 if it belongs to another employer
        if a["status"] == body.status:
            err(409, f"Application is already '{body.status}'.")
        ts = now_iso()
        d["status_history"].append({"id": rules.next_id(d["status_history"], "H"), "application_id": a["id"],
                                    "from_status": a["status"], "to_status": body.status, "changed_by": u["id"],
                                    "changed_at": ts, "note": body.note})
        a.update(status=body.status, updated_at=ts)
        log_event(d, "employer_update", application_id=a["id"], listing_id=a["listing_id"], to=body.status)
        return a

    return db.transact(tx, f"SkillBridge: {application_id} -> {body.status}")


# ---------------------------------------------------------------- moderator
@app.get("/moderator/queue")
def moderator_queue(u: dict = Depends(role_required("moderator"))):
    data = db.read()
    pending_l = [listing_view(l, data) for l in data["listings"] if l["status"] == "pending_review"]
    pending_e = [e for e in data["employers"] if e["status"] == "pending"]
    return {"employers": pending_e, "listings": pending_l}


@app.get("/moderator/listings")
def moderator_all_listings(u: dict = Depends(role_required("moderator"))):
    data = db.read()
    return [listing_view(l, data) for l in data["listings"]]


@app.post("/moderator/employers/{employer_id}/decision")
def employer_decision(employer_id: str, body: DecisionIn, u: dict = Depends(role_required("moderator"))):
    if body.decision not in ("approve", "return"):
        err(422, "Decision must be 'approve' or 'return'.")
    if body.decision == "return" and len(body.reason.strip()) < 5:
        err(422, "Please give a reason when returning an employer profile.")

    def tx(d):
        emp = find(d["employers"], employer_id)
        if not emp:
            err(404, "Employer not found.")
        if body.decision == "approve":
            emp.update(status="verified", moderation_note="")
        else:
            emp.update(status="returned", moderation_note=body.reason.strip())
        return emp

    return db.transact(tx, f"SkillBridge: employer {employer_id} {body.decision}")


@app.post("/moderator/listings/{listing_id}/decision")
def listing_decision(listing_id: str, body: DecisionIn, u: dict = Depends(role_required("moderator"))):
    if body.decision not in ("approve", "return"):
        err(422, "Decision must be 'approve' or 'return'.")
    if body.decision == "return" and len(body.reason.strip()) < 5:
        err(422, "Please give a reason when returning a listing.")

    def tx(d):
        l = find(d["listings"], listing_id)
        if not l:
            err(404, "Listing not found.")
        if l["status"] != "pending_review":
            err(409, "Only listings pending review can be decided.")
        if body.decision == "approve":
            if not rules.employer_verified(find(d["employers"], l["employer_id"])):
                err(409, "Verify the employer profile before approving its listings.")
            l["duplicate_of"] = rules.find_duplicates(l, d["listings"])
            if l["duplicate_of"] and not body.duplicate_reviewed:
                err(409, "Likely duplicate. Review the match and confirm before publishing.",
                    code="duplicate_review_required", duplicate_of=l["duplicate_of"])
            if parse_date(l["deadline"]) < today():
                err(409, "Deadline has already passed; return it for correction instead.")
            l.update(status="live", moderation_note="", updated_at=now_iso())
        else:
            l.update(status="returned", moderation_note=body.reason.strip(), updated_at=now_iso())
        return l

    return db.transact(tx, f"SkillBridge: {listing_id} {body.decision}")


@app.post("/moderator/listings/{listing_id}/flag-duplicate")
def flag_duplicate(listing_id: str, body: DuplicateIn, u: dict = Depends(role_required("moderator"))):
    def tx(d):
        l = find(d["listings"], listing_id)
        if not l or not find(d["listings"], body.duplicate_of):
            err(404, "Listing not found.")
        l.update(status="returned", duplicate_of=[body.duplicate_of], updated_at=now_iso(),
                 moderation_note=(body.reason.strip() or f"Duplicate of {body.duplicate_of}."))
        return l

    return db.transact(tx, f"SkillBridge: {listing_id} duplicate")


@app.post("/moderator/listings/{listing_id}/close")
def moderator_close(listing_id: str, u: dict = Depends(role_required("moderator"))):
    def tx(d):
        l = find(d["listings"], listing_id)
        if not l:
            err(404, "Listing not found.")
        l.update(status="closed", updated_at=now_iso())
        return l

    return db.transact(tx, f"SkillBridge: mod close {listing_id}")


@app.post("/moderator/listings/{listing_id}/unpublish")
def moderator_unpublish(listing_id: str, body: ReasonIn, u: dict = Depends(role_required("moderator"))):
    if len(body.reason.strip()) < 5:
        err(422, "Please give a reason for unpublishing.")

    def tx(d):
        l = find(d["listings"], listing_id)
        if not l:
            err(404, "Listing not found.")
        if l["status"] != "live":
            err(409, "Only live listings can be unpublished.")
        l.update(status="returned", moderation_note=f"Unpublished: {body.reason.strip()}", updated_at=now_iso())
        return l

    return db.transact(tx, f"SkillBridge: unpublish {listing_id}")


@app.get("/moderator/reports")
def reports(u: dict = Depends(role_required("moderator"))):
    data = db.read()
    ev = data["events"]
    searches = [e for e in ev if e["type"] == "search"]
    updates = [e for e in ev if e["type"] == "employer_update"]
    # response time = submitted -> first employer status change (hours)
    from datetime import datetime
    times = []
    for a in data["applications"]:
        first = min((h for h in data["status_history"]
                     if h["application_id"] == a["id"] and h["from_status"] is not None),
                    key=lambda h: h["changed_at"], default=None)
        if first:
            dt = datetime.fromisoformat(first["changed_at"]) - datetime.fromisoformat(a["submitted_at"])
            times.append(dt.total_seconds() / 3600)
    by_status = {s: sum(1 for a in data["applications"] if a["status"] == s) for s in APP_STATUSES}
    by_listing = {s: sum(1 for l in data["listings"] if l["status"] == s) for s in rules.LISTING_STATES}
    return {
        "searches": len(searches),
        "eligible_listings_found": sum(e.get("eligible", 0) for e in searches),
        "applications_submitted": sum(1 for e in ev if e["type"] == "application_submitted"),
        "employer_updates": len(updates),
        "avg_response_hours": round(sum(times) / len(times), 3) if times else None,
        "applications_by_status": by_status,
        "listings_by_state": by_listing,
    }


@app.post("/admin/reset")
def reset_demo(u: dict = Depends(role_required("moderator"))):
    db.replace(seed.build_seed())
    return {"ok": True, "message": "Demo data reset to the seeded records."}

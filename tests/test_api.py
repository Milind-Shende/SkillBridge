"""Scope scenarios from the SkillBridge brief. IDs match the seed / demo script."""
from datetime import date, timedelta

C = lambda n: f"candidate{n}@demo.skillbridge.in"
E1, E2, MOD = "employer1@demo.skillbridge.in", "employer2@demo.skillbridge.in", "moderator@demo.skillbridge.in"

def new_listing(**kw):
    base = dict(title="Fitter Apprentice - Test", trade="Fitter", worksite="Plot 99, Peenya, Bengaluru",
                location="Peenya", stipend=9000, seats=2, deadline=(date.today() + timedelta(days=20)).isoformat(),
                intake="2027-02", eligibility="ITI Fitter", min_age=18, max_age=30)
    return {**base, **kw}

def search_ids(client, h=None, **params):
    r = client.get("/listings", params=params, headers=h or {})
    assert r.status_code == 200
    return [i["id"] for i in r.json()["items"]]

# ---- visibility -------------------------------------------------------
def test_only_live_unexpired_listings_in_search(client):
    ids = search_ids(client)
    assert set(ids) == {"L-001", "L-002", "L-003", "L-010"}
    for hidden in ("L-004", "L-005", "L-006", "L-007", "L-008", "L-009"):  # pending/draft/returned/closed/EXPIRED
        assert hidden not in ids
        assert client.get(f"/listings/{hidden}").status_code == 404

def test_no_match_message(client):
    r = client.get("/listings", params={"location": "Mysuru"}).json()
    assert r["count"] == 0 and "No openings match" in r["message"]

# ---- happy path: full journey across three accounts --------------------
def test_full_journey(client, login):
    emp, mod, cand = login(E1), login(MOD), login(C(3))
    r = client.post("/employer/listings", json=new_listing(), headers=emp); assert r.status_code == 201
    lid = r.json()["id"]
    assert lid not in search_ids(client)                                     # draft: hidden
    assert client.post(f"/employer/listings/{lid}/submit", headers=emp).status_code == 200
    assert lid not in search_ids(client)                                     # pending: hidden
    assert client.post(f"/moderator/listings/{lid}/decision", json={"decision": "approve"}, headers=mod).status_code == 200
    assert lid in search_ids(client, cand)                                   # live: visible
    r = client.post("/applications", json={"listing_id": lid, "confirmed": True}, headers=cand)
    assert r.status_code == 201; aid = r.json()["id"]
    assert client.patch(f"/applications/{aid}/status", json={"status": "Shortlisted"}, headers=emp).status_code == 200
    mine = client.get("/applications/mine", headers=cand).json()
    app_ = next(a for a in mine if a["id"] == aid)
    assert app_["status"] == "Shortlisted"
    assert [h["to_status"] for h in app_["history"]] == ["Submitted", "Shortlisted"]
    assert client.post(f"/employer/listings/{lid}/close", headers=emp).status_code == 200
    assert lid not in search_ids(client, cand)                               # closed: gone from search
    rep = client.get("/moderator/reports", headers=mod).json()
    assert rep["applications_submitted"] == 1 and rep["employer_updates"] == 1

# ---- exceptions from the brief ----------------------------------------
def test_wrong_trade_cannot_apply(client, login):
    r = client.post("/applications", json={"listing_id": "L-001", "confirmed": True}, headers=login(C(2)))  # electrician -> fitter job
    assert r.status_code == 422 and r.json()["detail"]["code"] == "not_eligible"

def test_unverified_profile_cannot_apply_until_checked(client, login):
    h = login(C(5))
    r = client.post("/applications", json={"listing_id": "L-001", "confirmed": True}, headers=h)
    assert r.status_code == 422
    assert client.post("/candidate/verify", headers=h).status_code == 200
    assert client.post("/applications", json={"listing_id": "L-001", "confirmed": True}, headers=h).status_code == 201

def test_expired_and_closed_openings_reject_applications(client, login):
    h = login(C(4))  # electrician
    for lid in ("L-009", "L-008", "L-006"):
        r = client.post("/applications", json={"listing_id": lid, "confirmed": True}, headers=h)
        assert r.status_code == 409, lid

def test_double_tap_apply_creates_one_application(client, login):
    h = login(C(3))
    a = client.post("/applications", json={"listing_id": "L-001", "confirmed": True}, headers=h)
    b = client.post("/applications", json={"listing_id": "L-001", "confirmed": True}, headers=h)
    assert a.status_code == 201 and b.status_code == 409
    assert b.json()["detail"]["code"] == "duplicate_application"
    assert len([x for x in client.get("/applications/mine", headers=h).json() if x["listing_id"] == "L-001"]) == 1

def test_apply_requires_confirmation(client, login):
    r = client.post("/applications", json={"listing_id": "L-001"}, headers=login(C(3)))
    assert r.status_code == 400

def test_duplicate_listing_is_flagged_and_needs_review(client, login):
    mod = login(MOD)
    assert client.get("/moderator/queue", headers=mod).json()["listings"][1]["duplicate_of"] == ["L-001"]
    r = client.post("/moderator/listings/L-005/decision", json={"decision": "approve"}, headers=mod)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "duplicate_review_required"
    r = client.post("/moderator/listings/L-005/flag-duplicate", json={"duplicate_of": "L-001"}, headers=mod)
    assert r.json()["status"] == "returned"

def test_new_duplicate_detected_on_submit(client, login):
    emp = login(E1)
    body = new_listing(title="Repost", worksite="Plot 12, Peenya Industrial Area, Bengaluru", intake="2027-01")
    lid = client.post("/employer/listings", json=body, headers=emp).json()["id"]
    r = client.post(f"/employer/listings/{lid}/submit", headers=emp)
    assert "L-001" in r.json()["duplicate_of"]

def test_returned_listing_can_be_edited_and_resubmitted(client, login):
    emp, mod = login(E1), login(MOD)
    r = client.put("/employer/listings/L-007", json=new_listing(trade="Electrician", stipend=9000), headers=emp)
    assert r.status_code == 200
    assert client.post("/employer/listings/L-007/submit", headers=emp).json()["status"] == "pending_review"
    assert client.post("/moderator/listings/L-007/decision", json={"decision": "approve"}, headers=mod).json()["status"] == "live"

def test_return_requires_reason(client, login):
    r = client.post("/moderator/listings/L-004/decision", json={"decision": "return", "reason": ""}, headers=login(MOD))
    assert r.status_code == 422

# ---- permissions (backend) -------------------------------------------
def test_candidate_cannot_approve_listing(client, login):
    r = client.post("/moderator/listings/L-004/decision", json={"decision": "approve"}, headers=login(C(1)))
    assert r.status_code == 403

def test_employer_cannot_approve_own_listing(client, login):
    r = client.post("/moderator/listings/L-004/decision", json={"decision": "approve"}, headers=login(E1))
    assert r.status_code == 403

def test_employer_cannot_touch_other_employers_data(client, login):
    e1, e2 = login(E1), login(E2)
    assert client.get("/employer/listings/L-002/applications", headers=e1).status_code == 403   # A-002 belongs to E-002
    assert client.patch("/applications/A-002/status", json={"status": "Rejected"}, headers=e1).status_code == 403
    assert client.post("/employer/listings/L-002/close", headers=e1).status_code == 403
    assert client.put("/employer/listings/L-006", json=new_listing(), headers=e1).status_code == 403
    assert client.get("/employer/listings/L-002/applications", headers=e2).status_code == 200

def test_unauthenticated_and_wrong_role(client, login):
    assert client.get("/applications/mine").status_code == 401
    assert client.get("/moderator/queue", headers=login(C(1))).status_code == 403
    assert client.post("/admin/reset", headers=login(E1)).status_code == 403
    assert client.post("/auth/login", json={"email": C(1), "password": "wrong"}).status_code == 401

def test_invalid_status_rejected(client, login):
    r = client.patch("/applications/A-001/status", json={"status": "Hired"}, headers=login(E1))
    assert r.status_code == 422

def test_employer_profile_change_needs_reverification(client, login):
    emp, mod = login(E1), login(MOD)
    client.put("/employer/profile", json={"name": "Peenya Precision Works (fictional)", "area": "Peenya", "about": "x"}, headers=emp)
    assert "L-001" not in search_ids(client)                       # unverified employer hides its listings
    q = client.get("/moderator/queue", headers=mod).json()
    assert [e["id"] for e in q["employers"]] == ["E-001"]
    client.post("/moderator/employers/E-001/decision", json={"decision": "approve"}, headers=mod)
    assert "L-001" in search_ids(client)

# ---- demo reset ------------------------------------------------------
def test_reset_restores_seed(client, login):
    client.post("/applications", json={"listing_id": "L-001", "confirmed": True}, headers=login(C(3)))
    assert client.post("/admin/reset", headers=login(MOD)).status_code == 200
    assert client.get("/applications/mine", headers=login(C(3))).json() == []

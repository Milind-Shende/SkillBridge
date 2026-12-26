"""Fictional demo data. The same IDs are used in the app, tests and demo script.

Everything here is FICTIONAL. Dates are relative to "today" so the seed never
goes stale; L-009 is deliberately already past its deadline (expired case).
"""
from __future__ import annotations

from datetime import timedelta

from . import config
from .rules import BADGE, now_iso, today
from .security import hash_password


def _user(uid, role, name, email, **extra):
    salt = f"salt-{uid}"
    return {
        "id": uid, "role": role, "name": name, "email": email,
        "salt": salt, "password_hash": hash_password(config.DEMO_PASSWORD, salt), **extra,
    }


def build_seed() -> dict:
    t, ts = today(), now_iso()
    d = lambda n: (t + timedelta(days=n)).isoformat()  # noqa: E731

    cands = [
        ("C-001", "Ravi Kumar", "Fitter", "Peenya", 20, "verified"),
        ("C-002", "Anita Devi", "Electrician", "Yeshwanthpur", 22, "verified"),
        ("C-003", "Mohammed Irfan", "Fitter", "Jalahalli", 19, "verified"),
        ("C-004", "Suresh Gowda", "Electrician", "Peenya", 24, "verified"),
        ("C-005", "Lakshmi Narayan", "Fitter", "Nagasandra", 21, "pending"),  # check not done yet
        ("C-006", "Pooja Shetty", "Electrician", "Rajajinagar", 18, "verified"),
    ]
    profiles = [
        _user(cid, "candidate", name, f"candidate{i}@demo.skillbridge.in", trade=trade, area=area, age=age)
        for i, (cid, name, trade, area, age, _) in enumerate(cands, 1)
    ]
    profiles += [
        _user("U-E001", "employer", "Meena Rao (Peenya Precision Works)", "employer1@demo.skillbridge.in", employer_id="E-001"),
        _user("U-E002", "employer", "Karthik S (Sri Lakshmi Electricals)", "employer2@demo.skillbridge.in", employer_id="E-002"),
        _user("M-001", "moderator", "Demo Moderator", "moderator@demo.skillbridge.in"),
    ]
    verifications = [
        {"candidate_id": cid, "status": st, "checked_at": ts if st == "verified" else None,
         "note": f"{BADGE}: simulated ITI certificate check" if st == "verified" else "Not checked yet"}
        for cid, *_, st in cands
    ]
    employers = [
        {"id": "E-001", "name": "Peenya Precision Works (fictional)", "area": "Peenya Industrial Area",
         "about": "Fictional CNC and fitting shop.", "status": "verified", "moderation_note": "", "owner_id": "U-E001"},
        {"id": "E-002", "name": "Sri Lakshmi Electricals (fictional)", "area": "Peenya 2nd Stage",
         "about": "Fictional panel-wiring and electrical maintenance unit.", "status": "verified", "moderation_note": "", "owner_id": "U-E002"},
    ]

    W1, W2 = "Plot 12, Peenya Industrial Area, Bengaluru", "Unit 4, Peenya 2nd Stage, Bengaluru"

    def L(i, emp, title, trade, worksite, stipend, status, deadline, **kw):
        return {
            "id": f"L-{i:03d}", "employer_id": emp, "title": title, "trade": trade,
            "location": "Peenya", "worksite": worksite, "stipend": stipend, "seats": kw.pop("seats", 2),
            "min_age": 18, "max_age": 30, "eligibility": f"ITI {trade} (NCVT). Willing to work shifts.",
            "intake": "2027-01", "deadline": deadline, "status": status, "moderation_note": "",
            "duplicate_of": [], "created_at": ts, "updated_at": ts, **kw,
        }

    listings = [
        L(1, "E-001", "Fitter Apprentice - Assembly", "Fitter", W1, 9000, "live", d(30)),
        L(2, "E-002", "Electrician Apprentice - Panel Wiring", "Electrician", W2, 9500, "live", d(25)),
        L(3, "E-002", "Fitter Apprentice - Maintenance", "Fitter", W2, 8500, "live", d(20), seats=1),
        L(4, "E-001", "Fitter Apprentice - Tool Room", "Fitter", "Plot 14, Peenya Industrial Area, Bengaluru", 9200, "pending_review", d(40)),
        L(5, "E-001", "Fitter Apprentice - Assembly (repost)", "Fitter", W1, 9000, "pending_review", d(35)),  # duplicate of L-001
        L(6, "E-002", "Electrician Apprentice - Draft", "Electrician", W2, 9000, "draft", d(45)),
        L(7, "E-001", "Electrician Apprentice - Plant", "Electrician", W1, 7000, "returned", d(30),
          moderation_note="Stipend is below the demo minimum of INR 8,000. Please correct and resubmit."),
        L(8, "E-002", "Fitter Apprentice - Fabrication", "Fitter", W2, 8800, "closed", d(10)),
        L(9, "E-001", "Electrician Apprentice - Utilities", "Electrician", W1, 9000, "live", d(-5)),  # EXPIRED
        L(10, "E-002", "Electrician Apprentice - Testing", "Electrician", W2, 9800, "live", d(28)),
    ]
    listings[4]["duplicate_of"] = ["L-001"]

    applications = [
        {"id": "A-001", "listing_id": "L-001", "candidate_id": "C-001", "status": "Submitted", "submitted_at": ts, "updated_at": ts},
        {"id": "A-002", "listing_id": "L-002", "candidate_id": "C-002", "status": "Under review", "submitted_at": ts, "updated_at": ts},
    ]
    history = [
        {"id": "H-001", "application_id": "A-001", "from_status": None, "to_status": "Submitted", "changed_by": "C-001", "changed_at": ts, "note": ""},
        {"id": "H-002", "application_id": "A-002", "from_status": None, "to_status": "Submitted", "changed_by": "C-002", "changed_at": ts, "note": ""},
        {"id": "H-003", "application_id": "A-002", "from_status": "Submitted", "to_status": "Under review", "changed_by": "U-E002", "changed_at": ts, "note": ""},
    ]
    return {
        "profiles": profiles, "employers": employers, "listings": listings,
        "candidate_verifications": verifications, "applications": applications,
        "status_history": history, "events": [], "meta": {"seeded_at": ts, "version": 1},
    }

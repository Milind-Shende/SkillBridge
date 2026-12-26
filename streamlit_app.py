"""SkillBridge - Streamlit frontend (mobile-first, three role workspaces)."""
import os
from datetime import date, timedelta

import streamlit as st

# Streamlit Cloud "Secrets" -> environment, so the backend sees them.
try:
    for _k, _v in st.secrets.items():
        if isinstance(_v, str):
            os.environ.setdefault(_k, _v)
except Exception:
    pass

from frontend.client import Api, ApiError  # noqa: E402
from frontend.runner import backend_url  # noqa: E402

st.set_page_config(page_title="SkillBridge", page_icon="🛠️", layout="centered")

TRADES = ["Fitter", "Electrician"]
STATUSES = ["Submitted", "Under review", "Shortlisted", "Rejected", "Offered"]
STATE_LABEL = {"draft": "⚪ Draft", "pending_review": "🟡 Pending review", "live": "🟢 Live",
               "returned": "🟠 Returned for changes", "closed": "⚫ Closed"}
STATUS_ICON = {"Submitted": "📨", "Under review": "🔍", "Shortlisted": "⭐", "Rejected": "❌", "Offered": "🎉"}
DEMO = {
    "Candidate - Ravi Kumar (Fitter) C-001": "candidate1@demo.skillbridge.in",
    "Candidate - Anita Devi (Electrician) C-002": "candidate2@demo.skillbridge.in",
    "Candidate - Mohammed Irfan (Fitter) C-003": "candidate3@demo.skillbridge.in",
    "Candidate - Suresh Gowda (Electrician) C-004": "candidate4@demo.skillbridge.in",
    "Candidate - Lakshmi Narayan (Fitter, check pending) C-005": "candidate5@demo.skillbridge.in",
    "Candidate - Pooja Shetty (Electrician) C-006": "candidate6@demo.skillbridge.in",
    "Employer - Peenya Precision Works E-001": "employer1@demo.skillbridge.in",
    "Employer - Sri Lakshmi Electricals E-002": "employer2@demo.skillbridge.in",
    "Moderator": "moderator@demo.skillbridge.in",
}

st.markdown(
    """<style>
    .block-container {padding-top: 1.2rem; max-width: 760px;}
    .badge {background:#E3F3EC;color:#0B6E4F;border-radius:999px;padding:2px 10px;font-size:.78rem;font-weight:600;}
    .warn {background:#FFF4E0;color:#8A5300;border-radius:8px;padding:8px 12px;font-size:.9rem;}
    .muted {color:#5b6b64;font-size:.88rem;}
    </style>""",
    unsafe_allow_html=True,
)

BASE = backend_url()


def api() -> Api:
    return Api(BASE, st.session_state.get("token"))


def show_error(e: ApiError):
    st.error(e.message)
    for r in e.detail.get("reasons", []):
        st.markdown(f"- {r}")


def run(fn, *a, ok=None, **kw):
    """Call the API, show a friendly error, return result or None."""
    try:
        res = fn(*a, **kw)
        if ok:
            st.toast(ok, icon="✅")
        return res
    except ApiError as e:
        show_error(e)
        return None


def money(n: int) -> str:
    return f"₹{n:,}/month"


# ----------------------------------------------------------------- shared UI
def listing_card(l: dict, key: str, actions=None):
    with st.container(border=True):
        st.markdown(f"**{l['title']}**")
        badge = f"<span class='badge'>✔ {l['employer_badge']}</span>" if l.get("employer_badge") else ""
        st.markdown(f"{l['employer_name']} {badge}", unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        c1.markdown(f"💰 **{money(l['stipend'])}**")
        c2.markdown(f"📍 {l['location']} · {l['trade']}")
        st.markdown(f"<span class='muted'>Deadline {l['deadline']} · {l['seats']} seat(s) · intake {l['intake']}</span>",
                    unsafe_allow_html=True)
        with st.expander("Worksite & eligibility"):
            st.write(f"**Worksite:** {l['worksite']}")
            age = f"{l.get('min_age') or '–'} to {l.get('max_age') or '–'}"
            st.write(f"**Eligibility:** {l['eligibility'] or 'Not specified'} (age {age})")
        if actions:
            actions(l, key)


# ----------------------------------------------------------------- home / login
def home():
    st.title("🛠️ SkillBridge")
    st.markdown("**Find an ITI apprenticeship in Peenya, Bengaluru: see the stipend and eligibility upfront, "
                "apply once, and track your application.**")
    st.info("This is a **private demo** with fictional employers and candidates. "
            "A **✔ Verified in demo** badge means the moderator completed simulated checks.", icon="ℹ️")

    with st.container(border=True):
        st.subheader("Sign in to the demo")
        who = st.selectbox("Choose a demo account", list(DEMO), key="who")
        st.caption("Password for every demo account: `demo1234`")
        if st.button("Sign in", type="primary", use_container_width=True):
            res = run(api().post, "/auth/login", json={"email": DEMO[who], "password": "demo1234"})
            if res:
                st.session_state.update(token=res["token"], user=res["user"])
                st.rerun()
        with st.expander("Use a different email"):
            email = st.text_input("Email")
            pw = st.text_input("Password", type="password")
            if st.button("Sign in with email"):
                res = run(api().post, "/auth/login", json={"email": email, "password": pw})
                if res:
                    st.session_state.update(token=res["token"], user=res["user"])
                    st.rerun()

    st.subheader("Sample openings")
    res = run(api().get, "/listings")
    if res:
        for l in res["items"][:4]:
            listing_card(l, f"home-{l['id']}")
        st.caption("Sign in as a candidate to check your eligibility and apply.")


# ----------------------------------------------------------------- candidate
@st.dialog("Confirm and apply")
def apply_dialog(l: dict):
    st.markdown(f"**{l['title']}** at {l['employer_name']}")
    prev = run(api().get, f"/candidate/apply-preview/{l['id']}")
    if not prev:
        return
    st.markdown("**The employer will see:**")
    s = prev["shared_with_employer"]
    st.table({"Name": [s["name"]], "Trade": [s["trade"]], "Area": [s["area"]], "Age": [s["age"]],
              "Profile check": [s["profile_check"]]})
    if not prev["eligibility"]["eligible"]:
        st.error("You are not eligible for this opening:")
        for r in prev["eligibility"]["reasons"]:
            st.markdown(f"- {r}")
        return
    ok = st.checkbox("I confirm these details are correct and I want to share them.")
    if st.button("Submit application", type="primary", disabled=not ok, use_container_width=True):
        try:
            api().post("/applications", json={"listing_id": l["id"], "confirmed": True})
            st.session_state["flash"] = f"Application submitted for {l['title']} ✅"
            st.rerun()
        except ApiError as e:
            if e.detail.get("code") == "duplicate_application":
                st.warning("You have already applied to this opening. Check My Applications.")
            else:
                show_error(e)


def candidate_view():
    tab_find, tab_apps, tab_profile = st.tabs(["🔎 Find openings", "📋 My Applications", "👤 My profile"])
    me = api().get("/candidate/profile")
    prof, ver = me["profile"], me["verification"]

    with tab_find:
        c1, c2 = st.columns(2)
        trade = c1.selectbox("Trade", ["All"] + TRADES, index=(TRADES.index(prof["trade"]) + 1) if prof.get("trade") in TRADES else 0)
        loc = c2.text_input("Location", placeholder="e.g. Peenya")
        only = st.checkbox("Only show openings I'm eligible for")
        if st.button("Search", type="primary", use_container_width=True):
            st.session_state["search"] = dict(trade=None if trade == "All" else trade, location=loc or None,
                                              eligible_only=only, track=True)
        params = st.session_state.get("search") or dict(trade=None if trade == "All" else trade)
        res = run(api().get, "/listings", params={k: v for k, v in params.items() if v is not None})
        if res:
            if res["message"]:
                st.warning(res["message"])
            for l in res["items"]:
                def actions(l, key):
                    chk = l["eligibility_check"]
                    if l.get("my_application_id"):
                        st.success(f"You applied ({l['my_application_id']}).")
                    elif chk["eligible"]:
                        st.markdown("✅ **You are eligible**")
                        if st.button("Apply", key=f"apply-{key}", type="primary"):
                            apply_dialog(l)
                    else:
                        st.markdown("<div class='warn'>Not eligible yet:<br>" + "<br>".join("• " + r for r in chk["reasons"])
                                    + "</div>", unsafe_allow_html=True)
                listing_card(l, l["id"], actions)

    with tab_apps:
        apps = run(api().get, "/applications/mine") or []
        if not apps:
            st.info("You haven't applied to anything yet. Find an opening and tap Apply.")
        for a in apps:
            with st.container(border=True):
                st.markdown(f"**{a['listing_title']}** · {a['employer_name']}")
                st.markdown(f"{STATUS_ICON[a['status']]} **{a['status']}**  <span class='muted'>({a['id']})</span>",
                            unsafe_allow_html=True)
                with st.expander("Status history"):
                    for h in a["history"]:
                        st.markdown(f"- {h['changed_at'].replace('T', ' ')[:16]} → **{h['to_status']}**"
                                    + (f" _{h['note']}_" if h["note"] else ""))
        if st.button("Refresh", key="refresh-apps"):
            st.rerun()

    with tab_profile:
        st.markdown(f"**{prof['name']}** · `{prof['id']}`")
        with st.form("cprofile"):
            t = st.selectbox("Trade", TRADES, index=TRADES.index(prof["trade"]) if prof.get("trade") in TRADES else 0)
            area = st.text_input("Area you live in", prof.get("area", ""))
            age = st.number_input("Age", 14, 60, int(prof.get("age") or 18))
            if st.form_submit_button("Save profile"):
                if run(api().put, "/candidate/profile", json={"trade": t, "area": area, "age": int(age)}, ok="Profile saved"):
                    st.rerun()
        st.subheader("Simulated profile check")
        if ver and ver["status"] == "verified":
            st.markdown(f"<span class='badge'>✔ Verified in demo</span> · {ver['note']}", unsafe_allow_html=True)
        else:
            st.warning("Not completed. You need this before you can apply.")
            if st.button("Run simulated ITI check", type="primary"):
                if run(api().post, "/candidate/verify", ok="Profile check complete"):
                    st.rerun()


# ----------------------------------------------------------------- employer
def listing_form(existing: dict | None, key: str):
    e = existing or {}
    with st.form(key):
        title = st.text_input("Title", e.get("title", ""))
        c1, c2 = st.columns(2)
        trade = c1.selectbox("Trade", TRADES, index=TRADES.index(e["trade"]) if e.get("trade") in TRADES else 0)
        stipend = c2.number_input("Monthly stipend (₹)", 1000, 100000, int(e.get("stipend", 9000)), step=500)
        worksite = st.text_input("Worksite address", e.get("worksite", ""))
        c3, c4 = st.columns(2)
        seats = c3.number_input("Number of seats", 1, 100, int(e.get("seats", 2)))
        deadline = c4.date_input("Application deadline", date.fromisoformat(e["deadline"]) if e.get("deadline") else date.today() + timedelta(days=21))
        intake = st.text_input("Intake month (YYYY-MM)", e.get("intake", "2027-01"))
        elig = st.text_area("Eligibility", e.get("eligibility", "ITI NCVT certificate in the trade."))
        c5, c6 = st.columns(2)
        min_age = c5.number_input("Minimum age", 14, 60, int(e.get("min_age") or 18))
        max_age = c6.number_input("Maximum age", 14, 60, int(e.get("max_age") or 30))
        go = st.form_submit_button("Save opening" if existing else "Create draft", type="primary")
    if go:
        body = dict(title=title, trade=trade, worksite=worksite, location="Peenya", stipend=int(stipend),
                    seats=int(seats), deadline=deadline.isoformat(), intake=intake, eligibility=elig,
                    min_age=int(min_age), max_age=int(max_age))
        res = run(api().put, f"/employer/listings/{existing['id']}", json=body, ok="Saved") if existing \
            else run(api().post, "/employer/listings", json=body, ok="Draft created")
        if res:
            st.rerun()


def employer_view():
    emp = api().get("/employer/profile")
    st.subheader(emp["name"])
    if emp["status"] == "verified":
        st.markdown("<span class='badge'>✔ Verified in demo</span>", unsafe_allow_html=True)
    else:
        st.warning(f"Employer profile: **{emp['status']}**. {emp['moderation_note']} "
                   "Listings can't go live until the moderator verifies the profile.")

    tab_open, tab_new, tab_prof = st.tabs(["📌 My openings", "➕ New opening", "🏭 Profile"])
    with tab_open:
        listings = run(api().get, "/employer/listings") or []
        for l in listings:
            with st.container(border=True):
                st.markdown(f"**{l['title']}** `{l['id']}`")
                st.markdown(f"{STATE_LABEL[l['status']]} · {money(l['stipend'])} · {l['applicant_count']} applicant(s)")
                if l["moderation_note"]:
                    st.markdown(f"<div class='warn'>💬 Moderator: {l['moderation_note']}</div>", unsafe_allow_html=True)
                if l["status"] in ("draft", "returned"):
                    with st.expander("Edit"):
                        listing_form(l, f"edit-{l['id']}")
                    if st.button("Submit for review", key=f"sub-{l['id']}", type="primary"):
                        if run(api().post, f"/employer/listings/{l['id']}/submit", ok="Sent to moderator"):
                            st.rerun()
                if l["status"] != "closed" and st.button("Close opening", key=f"close-{l['id']}"):
                    if run(api().post, f"/employer/listings/{l['id']}/close", ok="Closed"):
                        st.rerun()
                if l["applicant_count"]:
                    with st.expander(f"Applicants ({l['applicant_count']})"):
                        apps = run(api().get, f"/employer/listings/{l['id']}/applications") or []
                        for a in apps:
                            c = a["candidate"]
                            st.markdown(f"**{c['name']}** ({c['id']}) · {c['trade']} · {c['area']} · age {c['age']}")
                            st.markdown(("✅ meets criteria" if a["meets_criteria"] else "⚠️ does not meet criteria")
                                        + f" · {c['profile_check']}")
                            new = st.selectbox("Status", STATUSES, index=STATUSES.index(a["status"]), key=f"st-{a['id']}")
                            if st.button("Update status", key=f"up-{a['id']}"):
                                if run(api().patch, f"/applications/{a['id']}/status", json={"status": new}, ok=f"Marked {new}"):
                                    st.rerun()
                            st.divider()
        if not listings:
            st.info("No openings yet. Create one in the next tab.")
    with tab_new:
        listing_form(None, "new-listing")
    with tab_prof:
        with st.form("eprof"):
            name = st.text_input("Company name", emp["name"])
            area = st.text_input("Area", emp["area"])
            about = st.text_area("About", emp["about"])
            if st.form_submit_button("Save (needs re-verification)"):
                if run(api().put, "/employer/profile", json={"name": name, "area": area, "about": about}, ok="Saved"):
                    st.rerun()


# ----------------------------------------------------------------- moderator
def moderator_view():
    tab_q, tab_all, tab_rep, tab_demo = st.tabs(["📥 Review queue", "📚 All listings", "📊 Demo report", "♻️ Demo data"])
    with tab_q:
        q = run(api().get, "/moderator/queue") or {"employers": [], "listings": []}
        if not q["employers"] and not q["listings"]:
            st.success("Queue is empty. Nothing waiting for review.")
        for e in q["employers"]:
            with st.container(border=True):
                st.markdown(f"🏭 **Employer: {e['name']}** `{e['id']}` · {e['area']}")
                st.write(e["about"])
                reason = st.text_input("Reason (required to return)", key=f"er-{e['id']}")
                c1, c2 = st.columns(2)
                if c1.button("Verify", key=f"ea-{e['id']}", type="primary"):
                    if run(api().post, f"/moderator/employers/{e['id']}/decision", json={"decision": "approve"}, ok="Verified"):
                        st.rerun()
                if c2.button("Return", key=f"ereturn-{e['id']}"):
                    if run(api().post, f"/moderator/employers/{e['id']}/decision", json={"decision": "return", "reason": reason}, ok="Returned"):
                        st.rerun()
        for l in q["listings"]:
            with st.container(border=True):
                st.markdown(f"📄 **{l['title']}** `{l['id']}` · {l['employer_name']}")
                st.markdown(f"{l['trade']} · {money(l['stipend'])} · {l['worksite']} · intake {l['intake']} · deadline {l['deadline']}")
                dup = l["duplicate_of"]
                if dup:
                    st.markdown(f"<div class='warn'>⚠️ Likely duplicate of {', '.join(dup)} (same employer, trade, worksite, intake). "
                                "Review the match before deciding.</div>", unsafe_allow_html=True)
                reviewed = st.checkbox("I reviewed the possible duplicate", key=f"dr-{l['id']}") if dup else False
                reason = st.text_input("Reason (required to return)", key=f"lr-{l['id']}")
                c1, c2, c3 = st.columns(3)
                if c1.button("Approve", key=f"la-{l['id']}", type="primary"):
                    if run(api().post, f"/moderator/listings/{l['id']}/decision",
                           json={"decision": "approve", "duplicate_reviewed": reviewed}, ok="Published"):
                        st.rerun()
                if c2.button("Return", key=f"lret-{l['id']}"):
                    if run(api().post, f"/moderator/listings/{l['id']}/decision", json={"decision": "return", "reason": reason}, ok="Returned"):
                        st.rerun()
                if dup and c3.button("Flag duplicate", key=f"lf-{l['id']}"):
                    if run(api().post, f"/moderator/listings/{l['id']}/flag-duplicate", json={"duplicate_of": dup[0], "reason": reason}, ok="Flagged"):
                        st.rerun()
    with tab_all:
        for l in run(api().get, "/moderator/listings") or []:
            with st.container(border=True):
                st.markdown(f"**{l['title']}** `{l['id']}` · {STATE_LABEL[l['status']]} · {l['employer_name']}")
                if l["status"] == "live":
                    reason = st.text_input("Reason to unpublish", key=f"ur-{l['id']}")
                    c1, c2 = st.columns(2)
                    if c1.button("Unpublish", key=f"un-{l['id']}"):
                        if run(api().post, f"/moderator/listings/{l['id']}/unpublish", json={"reason": reason}, ok="Unpublished"):
                            st.rerun()
                    if c2.button("Close", key=f"mc-{l['id']}"):
                        if run(api().post, f"/moderator/listings/{l['id']}/close", ok="Closed"):
                            st.rerun()
    with tab_rep:
        r = run(api().get, "/moderator/reports")
        if r:
            c = st.columns(2)
            c[0].metric("Searches", r["searches"])
            c[1].metric("Eligible listings found", r["eligible_listings_found"])
            c = st.columns(2)
            c[0].metric("Applications submitted", r["applications_submitted"])
            c[1].metric("Employer updates", r["employer_updates"])
            st.metric("Avg. response time (hours, simulated)", r["avg_response_hours"] if r["avg_response_hours"] is not None else "n/a")
            st.markdown("**Applications by status**")
            st.bar_chart(r["applications_by_status"])
            st.markdown("**Listings by state**")
            st.bar_chart(r["listings_by_state"])
            st.caption("Timestamps are simulated role-play data, recorded as test results, not real market behaviour.")
    with tab_demo:
        st.warning("Resets all profiles, listings and applications to the seeded demo records (one commit in the data repo).")
        if st.checkbox("I understand") and st.button("Reset demo data", type="primary"):
            if run(api().post, "/admin/reset", ok="Demo data reset"):
                st.rerun()


# ----------------------------------------------------------------- router
def main():
    user = st.session_state.get("user")
    if not user:
        home()
        return
    with st.sidebar:
        st.markdown(f"**{user['name']}**")
        st.caption(f"{user['role'].title()} · `{user['id']}`")
        if st.button("Sign out"):
            st.session_state.clear()
            st.rerun()
    st.title("🛠️ SkillBridge")
    if st.session_state.get("flash"):
        st.success(st.session_state.pop("flash"))
    try:
        {"candidate": candidate_view, "employer": employer_view, "moderator": moderator_view}[user["role"]]()
    except ApiError as e:
        if e.status == 401:
            st.session_state.clear()
            st.rerun()
        show_error(e)


main()

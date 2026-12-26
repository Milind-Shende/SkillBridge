# Test scenarios (same IDs in the seed data, automated tests and demo script)

| # | Scenario | Account(s) | Expected result | Automated test |
|---|----------|-----------|-----------------|----------------|
| 1 | Successful application | C-003 (Fitter) -> L-001 | Application created, status Submitted | `test_full_journey` |
| 2 | Wrong trade | C-002 (Electrician) -> L-001 (Fitter) | Blocked: "This opening is for Fitter..." | `test_wrong_trade_cannot_apply` |
| 3 | Expired opening | C-004 -> L-009 | Hidden from search, apply rejected | `test_expired_and_closed_openings_reject_applications` |
| 4 | Duplicate listing | Moderator -> L-005 (repost of L-001) | Flagged; approve needs duplicate review | `test_duplicate_listing_is_flagged_and_needs_review` |
| 5 | Cross-employer access | E-001 -> A-002 / L-002 | 403 on view, update, close | `test_employer_cannot_touch_other_employers_data` |
| 6 | Double-tap Apply | C-003 -> L-001 twice | One application; second gets 409 | `test_double_tap_apply_creates_one_application` |
| 7 | Candidate approves listing | C-001 -> L-004 | 403 | `test_candidate_cannot_approve_listing` |
| 8 | Employer approves own listing | E-001 -> L-004 | 403 | `test_employer_cannot_approve_own_listing` |
| 9 | Returned listing fixed and resubmitted | E-001 -> L-007 | Edit, resubmit, moderator approves | `test_returned_listing_can_be_edited_and_resubmitted` |
| 10 | Unchecked profile | C-005 -> L-001 | Blocked until simulated check done | `test_unverified_profile_cannot_apply_until_checked` |
| 11 | Closed opening leaves search | E-001 closes a live listing | Gone from search | `test_full_journey` |
| 12 | Reset | Moderator | Seed restored | `test_reset_restores_seed` |

## Five-minute demo script
1. Employer **E-001**: New opening -> Submit for review.
2. Moderator: approve it from the queue (note the duplicate warning on L-005).
3. Candidate **C-003**: search Fitter, see stipend/eligibility, Apply (confirm shared details).
4. Tap Apply on the same opening again -> duplicate blocked.
5. Employer: Shortlist C-003. Candidate: open **My Applications** and see the update.
6. Moderator: Demo report, then Reset demo data.

# DEMO.md — 5-minute script

Setup: `uvicorn backend.main:app` → http://127.0.0.1:8000 → login screen → **Reset demo data**.
Switch role with **Switch user** (top right) and the dropdown (password `demo` is prefilled).
Works without an API key (offline planner + deterministic judge); with `ANTHROPIC_API_KEY` the LLM drives the same tools.

| # | Who | Clicks | What to say (annex targets in **bold**) |
|---|---|---|---|
| 1 | **Nassim** (manager) · 30s | *New request* → click **Submit to HR** empty (validation shows) → fill: "Key Account Manager", 3, "Oran (2), Tlemcen (1)", reason, responsibilities, must-have "French, English", nice "CRM, 3y experience" → **Submit to HR** | Must-have = what cannot be learned in a few weeks; the rest is nice-to-have. |
| 2 | **Samira** (HR) · 40s | *Inbox* → the new request → **Ask for more info** ("budget code?") → amber "Needs info" banner. Open *Requests*: compare with *HR Intern* (red **Rejected** + reason) | **NEEDS_INFO ≠ REJECTED**: different state, colour and wording. A rejection without reason is refused (422). |
| 3 | **Nassim** · 15s | Request → edit → **Resubmit to HR**; **Samira** → **Approve** | Manager follows status without calling HR; every step is notified (bell). |
| 4 | **Inès** (recruiter) · 40s | *Postings* → *Account Manager*: version selector v1 / v2, *Version history* shows "− must: 3y experience" | Postings are **versioned, never overwritten**; Yacine was evaluated on v1. |
| 5 | **Inès** · 45s | *Postings* → *Data Analyst* → **✦ Search resumes** ("banking projects with Power BI") | **30 resumes searched**, retained ones show **exact quotes** (Power BI + bank project); expand *Not retained*: "2-day Power BI course" = **training only**. **Shortlist…** one result. |
| 6 | **Inès** · 15s | *Account Manager* → Lina (Received) → **Reject…** with empty reason → blocked; enter reason → done | **Mandatory rejection reason**. |
| 7 | **Karim** (coordinator) · 45s | **✦ Assistant** → "Schedule interviews for the shortlisted Data Analyst candidates" → expand *tool steps* → proposal → **Confirm** | Agent: shortlist → posting must-haves → evaluators by skill → availability → conflict ("Mehdi not available before Thu: replaced by Rania") → **proposal → human confirm** → questions generated per evaluator. Nothing is written before Confirm. |
| 8 | **Sarah** (candidate) · 20s | *My interviews* → **Confirm this slot** or **Ask for another date**; plain-language timeline | Candidate never sees internal notes or reject reasons. |
| 9 | **Mehdi** (evaluator) · 40s | *My interviews* → Sarah (English) → rubric "posting **v2**", *English* assigned to him is required → submit. Then type `#/external_evaluator/applications/38` in the URL | **Same rubric pinned to the posting version**. Old Digital Marketing file → "You do not have access" (**access ends 30 days after the interview closed**). Optional: *Withdraw from interviews…* → Sarah notified; Karim's assistant "Mehdi withdrew: reschedule his interviews" keeps the slot with Amel. |
| 10 | **Samira** · 45s | *Decisions* → Yacine → *Compare evaluations*: divergences + **Points to verify** ("3y experience was must-have in v1, only nice-to-have in v2", "Amel did not assess…") → **Record my verdict** = Select | **HR compares manager vs evaluators**; state "Waiting manager". |
| 11 | **Nassim** · 20s | *Candidates* → Yacine → **Record my verdict** (Select → *Final*; Select no one → *HR and manager disagree*) | **Dual approval**; every vote is kept (append-only) with author and date. |
| 12 | **Samira** · 20s | *Audit log* (purple rows = AI, after confirmation) → *Inbox* → *Recruitments* → Account Manager | **Full history of one recruitment on one screen.** |

Extra if asked: Karim opens an interview → **Cancel interview** with reason → Sarah gets a notification (**interview cancel notifies candidate**).

## Fallbacks
- AI key missing / API down → the offline planner answers automatically (warning shown), app keeps working.
- Data in a weird state → **Reset demo data** on the login screen (or `python -m backend.seed`).

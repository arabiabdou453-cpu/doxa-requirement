# AGENTS.md — Doxa Recruitment Platform (Hackathon MVP)

> Any AI agent reading this file: follow it exactly. Read fully before writing code.
> Goal: working end-to-end demo in ~24h. Speed > perfection. Never over-engineer.

## 0. PRODUCT
Digitize Doxa's 9-step recruitment process:
1 Need (manager) → 2 HR review → 3 Job posting (recruiter) → 4 Search strategy (recruiter→HR) → 5 Applications received → 6 Pre-screening (recruiter) → 7 Evaluation (internal evaluator schedules, operational evaluators score) → 8 Summary (recruiter→HR) → 9 Final decision (HR **and** manager must both approve).

Out of scope: external posting, application collection. Resumes are pre-seeded and linked to postings.

## 1. STACK (fixed, do not change)
- Backend: Python 3.11+, FastAPI, SQLModel, SQLite (`app.db`)
- Auth: JWT (python-jose), role claim, bcrypt
- Frontend: vanilla JS (ES modules) + Tailwind CDN, single SPA, hash router
- AI: Anthropic API (tool use) + ChromaDB (or in-memory cosine fallback) for RAG
- Files: `./uploads`, text extraction via `pypdf`
- No Docker, no Redis, no Celery, no migrations (create_all + seed script)

## 2. REPO LAYOUT
```
/backend
  main.py            # app, routers, CORS
  db.py              # engine, session dep
  models.py          # all SQLModel tables
  schemas.py         # pydantic IO
  auth.py            # login, JWT, require_role()
  workflow.py        # THE state machine (single source of truth)
  routers/ requests.py postings.py applications.py interviews.py evaluations.py decisions.py audit.py
  ai/ rag.py tools.py agent.py prompts.py
  seed.py            # users, postings, ~30 fake resumes, reset endpoint
/frontend
  index.html  app.js  api.js  router.js  store.js
  /components  (reusable: table, timeline, form, modal, badge, toast, empty-state)
  /views/{manager,hr,recruiter,evaluator_internal,evaluator_external,candidate}
/AGENTS.md  /README.md  /DEMO.md
```

## 3. ROLES (6 spaces)
`manager`, `hr`, `recruiter`, `internal_evaluator`, `external_evaluator` (operational assessor), `candidate`.
Each role has its own view folder and navigation. Navigation/actions adapt to role + entity status.

## 4. DATA MODEL
```
User(id, name, email, password_hash, role, skills[])
Request(id, manager_id, title, headcount, location, reason, responsibilities, status, reject_reason, created_at)
JobPosting(id, request_id, version, content, must_have[], nice_to_have[], is_current)   # versioned, never overwrite
SearchStrategy(id, posting_id, channels[], status, approved_by)
Application(id, posting_id, candidate_id, resume_path, resume_text, status, reject_reason)
Interview(id, application_id, evaluator_id, slot_start, slot_end, kind, status, posting_version)
Evaluation(id, interview_id, posting_version, criteria_scores JSON, comment, overall)
Decision(id, application_id, actor_id, actor_role, verdict, comment, created_at)
AuditLog(id, actor_id, action, entity, entity_id, payload JSON, ts)
Notification(id, user_id, message, read, ts)
Assignment(id, user_id, posting_id)   # external evaluators see only assigned postings
```

## 5. STATE MACHINE (workflow.py) — HARD RULES
Request: `DRAFT → SUBMITTED → NEEDS_INFO ↔ SUBMITTED → APPROVED | REJECTED`
Posting: `DRAFT → PENDING_HR → APPROVED → PUBLISHED`
Application: `RECEIVED → SHORTLISTED | REJECTED → INTERVIEW_SCHEDULED → EVALUATED → SENT_TO_HR → DECIDED(selected|none)`
Decision: final only when **HR approve AND manager approve** exist; otherwise `PENDING_BOTH`. HR may request extra evaluation (→ back to INTERVIEW_SCHEDULED).

Rules:
1. ALL transitions go through `advance(entity, action, user, payload)`. No router mutates `status` directly.
2. `advance` checks: role allowed, current state valid, required payload present, then writes AuditLog and Notification, in one transaction.
3. `NEEDS_INFO` is NOT `REJECTED` (distinct state, distinct UI wording).
4. Rejection (request or application) requires non-empty `reject_reason`.
5. Editing a posting creates a new `version`; old versions stay readable. Interviews/Evaluations store `posting_version` used.
6. Decisions are append-only; changing a decision = new row.
7. Return HTTP 403 for wrong role, 409 for invalid transition, 422 for missing fields.

## 6. ACCESS RULES
- Candidate: only own applications + status timeline.
- Manager: own requests, shortlisted applications of own postings, evaluations summary.
- Recruiter: all postings/applications they own.
- Internal evaluator: all interviews, evaluators' availability.
- External evaluator: ONLY applications with an interview assigned to them, ONLY while interview is not closed > 30 days; no access to unrelated postings.
- HR: everything in the recruitment, read-only on resumes except decision.
- Enforce in `require_role()` + per-entity ownership checks. Never trust frontend.

## 7. AI FEATURES (build in this order, stop when time runs out)
**A. RAG on resumes** (`ai/rag.py`)
- Chunk resume_text (~300 tokens), embed, store with application_id + posting_id.
- `search_resumes(query, posting_id)` → top-k chunks → LLM judges each candidate: `{application_id, relevant: bool, reasoning, quotes[]}`.
- LLM must distinguish real project experience vs. a short training course. Quote exact passages. Never invent facts not in the chunks.
- Scope retrieval by user permissions.

**B. Chatbot with tools** (`ai/agent.py`, `ai/tools.py`)
- Tools: `list_applications`, `shortlist`, `reject(reason)`, `list_evaluator_availability`, `propose_reschedule`, `reschedule_interviews`, `search_resumes`, `get_posting_versions`, `compare_evaluations`.
- Tool schema per role: only expose tools the current role may use.
- **Any tool that modifies data = 2 steps**: tool returns a `proposal` → UI shows confirm → `POST /ai/confirm/{proposal_id}` executes via `workflow.advance`. The LLM never writes directly.

**C. Orchestration demo**
- Prompt: "Schedule interviews for shortlisted candidates." Agent loop: get shortlist → derive skills from posting `must_have` → find evaluators by skills → check availability → build schedule → if conflict, find alternative → return proposal → on approval, generate interview questions per evaluator.
- Max 8 tool-call iterations. Log every step to AuditLog.

**D. Decision helper (HR)**: `compare_evaluations(application_id)` → table of criteria, manager vs evaluators, divergences, "points to verify".

### AI rules
- System prompt per role in `ai/prompts.py`. Include role, allowed tools, "answer only from provided documents, cite sources".
- Temperature low. Model name in env var `ANTHROPIC_MODEL`. Key in `.env`, never committed.
- If AI call fails → return graceful error, app keeps working.

## 8. API CONVENTIONS
- REST, JSON, prefix `/api`. Auth header `Authorization: Bearer <jwt>`.
- Pagination `?page=&size=`, sort `?sort=`, filters as query params on list endpoints.
- Errors: `{ "detail": "...", "code": "..." }`.
- OpenAPI at `/docs` is the contract. Frontend agents read it, do not guess.

## 9. FRONTEND RULES
- Modular: one file per component/view, reusable components in `/components`.
- Every list view: loading state, empty state, error state, search, filter, sort, pagination.
- Forms: client validation + server error display; conditional fields (e.g., reject_reason shown on reject).
- Status shown as badge + timeline on every entity.
- Responsive (Tailwind). No framework build step.
- Role switch in demo: login dropdown of seeded users.

## 10. AGENT TEAM & OWNERSHIP
Agents work in parallel; never edit files owned by another agent. Need a change → write it in `HANDOFF.md`.

| Agent | Owns | Deliverable |
|---|---|---|
| ARCHITECT | models.py, schemas.py, db.py, workflow.py, auth.py | Contract + state machine, done FIRST |
| BACKEND | routers/*, seed.py | CRUD + transitions via `advance` |
| FRONTEND | /frontend/** | 6 role views against OpenAPI |
| AI | /backend/ai/** | RAG, tools, agent, confirm flow |
| QA | tests/, DEMO.md | Smoke tests + demo script |

Order: ARCHITECT → (BACKEND ‖ FRONTEND-shell ‖ AI-rag) → integration → AI-agent → QA/polish.

## 11. GLOBAL RULES FOR ALL AGENTS
1. Read this file and existing code before writing. Do not duplicate what exists.
2. Small commits, one concern each. Run the app after each change; never leave it broken.
3. Edit only your owned files. Do not rewrite whole files when a targeted edit works.
4. No new dependencies without adding them to `requirements.txt` and noting in HANDOFF.md.
5. No hardcoded secrets. No real personal data (seed data is fake).
6. No dead code, no TODO placeholders in the demo path. Cut scope instead of half-building.
7. Validate all input server-side. Never trust role from the client body.
8. If the spec is ambiguous, choose the simplest interpretation, document it in HANDOFF.md, continue. Do not block.
9. Keep answers/code concise. Report what changed in ≤5 bullets.
10. Priority when time is short: core 9-step flow > access control > 1 AI feature (RAG) > chatbot > orchestration > polish.

## 12. MVP DEFINITION OF DONE
- [ ] Login as each of 6 roles; each sees own space.
- [ ] A request goes manager → HR (approve / needs info / reject with reason) → posting versioned.
- [ ] Applications listed per posting; recruiter shortlists/rejects with reason; candidate sees status.
- [ ] Interviews scheduled; evaluators fill the same rubric tied to posting version.
- [ ] Recruiter summary → HR + manager dual approval → decision recorded with author/date.
- [ ] Audit log viewable by HR; full history of one recruitment reconstructable on one screen.
- [ ] ≥1 AI scenario working end-to-end with confirmation step (RAG resume search recommended).
- [ ] Seed/reset button; DEMO.md with a 5-minute script.

## 13. SEED DATA (seed.py)
Users: 1 hr (Samira), 1 manager (Nassim), 1 recruiter (Inès), 1 internal evaluator, 2 external evaluators (Mehdi + 1 other; with skills), 3 candidates (incl. Sarah). 
Postings: "Account Manager (Oran/Tlemcen)" with must_have `[French, English]`, nice_to_have `[CRM, 3y experience]`; "Data Analyst" with ~30 resumes (some banking + Power BI, some only a 2-day course).
Evaluators' availability slots over next 5 days.

## 14. DEMO SCRIPT TARGETS (from audit annex)
Posting version pinned to evaluation • NEEDS_INFO ≠ REJECTED • mandatory rejection reason • external evaluator loses access to old recruitments • interview cancel notifies candidate • RAG separates real Power BI/banking experience from a short course • HR compares manager vs evaluator opinions with "points to verify".

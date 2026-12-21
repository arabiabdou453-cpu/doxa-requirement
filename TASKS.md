# TASKS.md — Task Board
Rule: take the first unchecked task of YOUR agent whose dependencies are done. Check it off in the same commit. Never take another agent's task.
Legend: [ ] todo · [~] in progress (add your agent name) · [x] done · [!] blocked (explain in HANDOFF.md)

## ARCHITECT (blocks everyone — finish first, target H0–4)
- [x] A1 `models.py`: all tables from AGENTS.md §4
- [x] A2 `db.py`: engine, `get_session` dependency, `create_all`
- [x] A3 `auth.py`: login, JWT with role claim, `require_role(*roles)`, `get_current_user`
- [x] A4 `schemas.py`: pydantic IO for every entity
- [x] A5 `workflow.py`: `advance(entity, action, user, payload)` + transition table + audit + notification
- [x] A6 `requirements.txt`, `.env.example`, `main.py` skeleton (routers mounted empty)
- [x] A7 Post "CONTRACT READY" in HANDOFF.md

## BACKEND (needs A7)
- [x] B1 `seed.py` + `POST /api/dev/reset` (users, postings, resumes, availability slots)
- [x] B2 `/api/auth/login`, `/api/me`
- [x] B3 requests router: create, submit, list, detail, hr review (approve / needs_info / reject+reason), resubmit
- [x] B4 postings router: create draft, new version, submit to HR, approve, versions list
- [x] B5 search strategy: propose (recruiter), approve (HR)
- [x] B6 applications router: list (paginated/filter/sort), detail, shortlist, reject+reason, resume download (permission-checked)
- [x] B7 interviews router: schedule, confirm/propose alternative (candidate), cancel (notify), reschedule, availability list
- [x] B8 evaluations router: submit rubric tied to posting_version
- [x] B9 summary + decisions router: send to HR, manager decision, HR decision, dual-approval rule, request extra evaluation
- [x] B10 audit router (HR) + notifications router + timeline endpoint per recruitment
- [x] B11 Assignment-based access for external evaluators

## FRONTEND (needs A7; use OpenAPI at /docs)
- [x] F1 shell: `index.html`, `router.js`, `api.js` (JWT, 401 handling), `store.js`, login page with seeded-user dropdown
- [x] F2 components: table (search/filter/sort/pagination), status badge, timeline, form field + errors, modal, toast, empty/loading/error states
- [x] F3 manager views: new request form, my requests + status, review shortlisted candidates, decision
- [x] F4 HR views: request queue (approve / needs info / reject), strategy approval, final decision + comparison
- [x] F5 recruiter views: postings, applications table, shortlist/reject, interview overview, summary
- [x] F6 internal evaluator views: assign evaluators, schedule, reschedule
- [x] F7 external evaluator views: assigned interviews, resume viewer, rubric form
- [x] F8 candidate views: my applications + timeline, confirm/alternative slot
- [x] F9 chat widget (calls `/api/ai/chat`, shows proposals with Confirm/Cancel)
- [x] F10 responsive pass + notification bell

## AI (needs A7)
- [x] I1 `rag.py`: text extraction, chunking, embeddings, `search_resumes`
- [x] I2 `prompts.py`: one system prompt per role
- [x] I3 `/api/ai/search` endpoint with judged results + quotes
- [x] I4 `tools.py`: tool registry with role filtering; mutating tools return proposals
- [x] I5 `agent.py`: tool loop (max 8 iterations), `/api/ai/chat`, `/api/ai/confirm/{id}`
- [x] I6 orchestration scenario: schedule interviews for shortlist
- [x] I7 `compare_evaluations` for HR

## QA (continuous)
- [x] Q1 smoke test: full 9-step flow via API
- [x] Q2 access tests: each role denied on others' data
- [x] Q3 transition tests: invalid transitions return 409
- [x] Q4 fill `DEMO.md` with real click path, rehearse
- [x] Q5 final reset + freeze

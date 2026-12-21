# HANDOFF.md — Cross-agent log
Append-only. Newest at bottom. Format:
`[YYYY-MM-DD HH:MM] FROM → TO | type | message`
Types: CONTRACT · REQUEST · BLOCKED · DECISION · ASSUMPTION · DONE

## Open decisions / assumptions
<!-- Ambiguous spec? Choose simplest, log here, keep going. -->
- **Posting versioning**: one row per version. `root_id` (= id of v1) is the stable posting id used by applications,
  strategies, assignments and URLs; `is_current` marks the live version. Interviews pin `posting_version`; evaluations
  copy it; the rubric is always built from the pinned version (must-have + nice-to-have).
- **Publishing requires an approved search strategy** (step 4 gates the publication).
- **Final decision**: `DECIDED` when the *latest* HR verdict and the *latest* manager verdict agree (`selected` or `none`).
  States shown: PENDING_BOTH / PENDING_HR / PENDING_MANAGER / CONFLICT / FINAL. Decisions are append-only; a changed
  vote is a new row. `request_extra` starts a new decision epoch (older votes kept but no longer counted).
- **Manager opinion** is stored as an `Evaluation` with `evaluator_role="manager"` (no interview), on the same rubric.
- **Fields added to the §4 model**: User.is_demo (login dropdown), Request.must_have/nice_to_have/info_request,
  JobPosting.root_id/status/recruiter_id/hr_comment/change_note, Application.summary/shortlist_note/final_verdict/decided_at/
  decision_epoch, Interview.skills/questions/candidate_note/confirmed_at/closed_at/cancel_reason, Evaluation.application_id/
  evaluator_id/evaluator_role, Decision.epoch, AuditLog.actor_role/request_id (one-screen recruitment history),
  Notification.link. New tables: `Availability` (evaluator slots), `Proposal` (AI 2-step confirm).
- **External evaluator access**: only applications with an own, non-withdrawn interview, and only until 30 days after
  `closed_at`. `Assignment` rows are created when an interview is scheduled.
- **Interview withdrawal**: evaluator withdraws → `WITHDRAWN`, candidate told "date may change", coordinator reschedules.
  If the same slot is kept with another qualified evaluator and the candidate had confirmed, the interview stays CONFIRMED.
- **Dates** are naive local time (single-site demo). JWT `exp` uses UTC.
- **Seed**: a third external evaluator (Rania, not in the login dropdown) exists so the scheduler can show a
  "replaced by" conflict resolution. All people, companies and resumes are fictional and generated.
- **Generic action endpoints** `/api/entities/{type}/{id}/actions[/{action}]`: the UI renders buttons from the
  server's allowed actions; every change still goes through `workflow.advance`.

## Log
[start] ALL | DECISION | Stack fixed per AGENTS.md §1. No Java.
[2026-12-20] ARCHITECT → ALL | CONTRACT | models/schemas/auth/workflow ready; OpenAPI at /docs is the contract.
[2026-12-20] ARCHITECT → ALL | DECISION | `bcrypt` used directly instead of `passlib[bcrypt]` (passlib is unmaintained and breaks with bcrypt ≥4.1). requirements.txt updated.
[2026-12-20] AI → ALL | DECISION | RAG uses the in-memory fallback allowed by AGENTS.md §1 (TF-IDF cosine over line-preserving chunks, no embedding service): `chromadb` removed from requirements.txt. Judge = LLM with verbatim quote verification, or a deterministic section-aware judge (experience vs training course) when no key is set.
[2026-12-20] AI → ALL | DECISION | No API key / AI error → offline planner calling the same tools and producing the same proposals; a warning is shown. Default model `claude-sonnet-5-5`, override with `ANTHROPIC_MODEL`.
[2026-12-20] BACKEND → FRONTEND | DECISION | UI served by FastAPI at `/` (single port 8000); `api.js` also works when served on :5500 (CORS_ORIGINS).
[2026-12-21] DEPLOY → ALL | DECISION | Public demo on Vercel (https://doxa-recruitment.vercel.app). New files: `app.py` (entrypoint re-exporting `backend.main:app`), `vercel.json` (`framework: fastapi`), `.vercelignore`. `db.py` uses `/tmp` for SQLite + uploads when `VERCEL` is set; `main.py` seeds on cold start. `JWT_SECRET` is a sensitive Vercel env var. No new dependencies. Trade-off: demo data is per instance and resets on recycle.
[2026-12-21] QA → ALL | DONE | 5 pytest scenarios (9-step flow, access rules, RAG, orchestration + reschedule, HR compare); every role's pages checked in the browser; DEMO.md filled with the real click path.

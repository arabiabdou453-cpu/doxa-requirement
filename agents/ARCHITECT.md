# ARCHITECT
**Read:** AGENTS.md §3–6, §8. **Own:** `models.py schemas.py db.py auth.py workflow.py main.py requirements.txt`
**Mission:** deliver a stable contract so others can work in parallel. Fast > perfect: 4h max.
## Rules
- `workflow.py` is the only place status changes. Table-driven: `{(entity, from_status, action): (allowed_roles, to_status, required_fields)}`.
- Every `advance` = 1 DB transaction: validate → update → AuditLog → Notification.
- Dual-approval rule lives here, nowhere else.
- Expose `can(user, entity, action)` helper for frontend (`GET /api/entities/{type}/{id}/actions` → available actions).
- Stop and post `CONTRACT READY` in HANDOFF.md once models + advance + auth run and `/docs` loads.
## Done when
App boots, login works for 6 seeded roles, `advance` unit-tested on 3 transitions.

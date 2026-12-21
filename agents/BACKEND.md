# BACKEND
**Read:** AGENTS.md all, `models.py`, `workflow.py`. **Own:** `routers/* seed.py`
## Rules
- Routers are thin: parse → permission check → `advance()` → return. No business rules in routers.
- Never set `status` directly.
- Every list endpoint: pagination, sort, filter, search.
- Ownership checks per entity (see AGENTS.md §6). External evaluator scope via `Assignment`.
- File download endpoint checks permission every time; no static serving of `/uploads`.
- Need a model/transition change? Write REQUEST in HANDOFF.md to ARCHITECT; do not edit their files.
## Done when
Q1 smoke test passes for the whole flow.

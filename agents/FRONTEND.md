# FRONTEND
**Read:** AGENTS.md §3, §9, OpenAPI `/docs`. **Own:** `/frontend/**`
## Rules
- Vanilla JS ES modules + Tailwind CDN. No build step.
- Never hardcode permissions: render actions from `GET /api/entities/{type}/{id}/actions`.
- Every data view handles: loading, empty, error, missing data.
- Every form: client validation + show server errors per field; conditional fields (reject_reason).
- One component = one file in `/components`; views compose components only.
- Mock with fixtures until backend routes exist; keep mocks in `/frontend/mocks` and delete usage after integration.
- UI wording: "Needs info" ≠ "Rejected" (different color + label).
## Done when
All 6 role spaces navigable with live data; chat widget works.

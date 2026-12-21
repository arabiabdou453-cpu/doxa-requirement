# AI
**Read:** AGENTS.md §7. **Own:** `/backend/ai/**`
## Rules
- LLM never writes to DB. Mutations = proposal → user confirm → `workflow.advance`.
- Tools exposed depend on role. Retrieval filtered by user permissions BEFORE the LLM sees data.
- RAG answers must cite `application_id` + exact quoted passage; if not found say so. No invention.
- Distinguish real project experience from short training/course mentions (put this in the judge prompt).
- Tool loop max 8 iterations; log each tool call in AuditLog (actor = user, payload.via = "ai").
- Temperature ≤ 0.2. Model from `ANTHROPIC_MODEL`. Timeout 30s, graceful error.
- Priority: RAG (I1–I3) → chatbot (I4–I5) → orchestration (I6) → HR comparison (I7).
## Done when
Demo steps 4, 6, 9 in DEMO.md work live.

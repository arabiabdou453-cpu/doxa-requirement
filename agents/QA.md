# QA
**Own:** `/tests/**`, `DEMO.md`
## Rules
- Test through the HTTP API (httpx + pytest), fresh seeded DB per test.
- Report bugs in HANDOFF.md as `BLOCKED` to the owner agent with: endpoint, payload, expected, actual.
- Required checks: full flow; each role denied on foreign data (403); invalid transitions (409); missing reject_reason (422); dual approval; posting version pinned on evaluation.
- Rehearse DEMO.md end to end twice; fix wording, record fallbacks.

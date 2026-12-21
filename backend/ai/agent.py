"""Chatbot with tools + orchestration (AGENTS.md 7.B/7.C).

LLM mode: Anthropic tool-use loop, max 8 tool iterations, role-filtered tools, every call audited.
Offline mode (no key / API down): a deterministic planner runs the SAME tools in the same order for the
demo scenarios, so the app keeps working and every proposal still needs the user's confirmation.
"""
import json
import re

from sqlmodel import Session, select

from backend.ai import llm
from backend.ai.prompts import system_for
from backend.ai.tools import run_tool, tools_for
from backend.auth import can_view_posting
from backend.clock import now
from backend.errors import ApiError
from backend.models import Application, JobPosting, User

MAX_ITER = 8


def _short(result: dict) -> str:
    txt = json.dumps(result, default=str)
    return txt if len(txt) < 12000 else txt[:12000] + "...(truncated)"


def _collect(result: dict, proposals: list, extras: dict):
    if result.get("proposal_id"):
        proposals.append({k: result.get(k) for k in ("proposal_id", "kind", "summary", "items", "notes", "unscheduled", "unresolved")})
    if "results" in result and "query" in result:
        extras["search"] = result
    if "points_to_verify" in result:
        extras["compare"] = result


def chat(session: Session, user: User, messages: list[dict]) -> dict:
    if user.role == "candidate":
        raise ApiError(403, "The assistant is for Doxa staff", "forbidden_role")
    if llm.available():
        try:
            return _chat_llm(session, user, messages)
        except Exception as e:  # graceful degradation
            out = _chat_offline(session, user, messages)
            out["warning"] = f"AI service unavailable ({type(e).__name__}); answered with the offline planner."
            return out
    out = _chat_offline(session, user, messages)
    out["warning"] = "No ANTHROPIC_API_KEY configured: offline planner (same tools, same confirmation step)."
    return out


def _chat_llm(session: Session, user: User, messages: list[dict]) -> dict:
    msgs = [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] in ("user", "assistant") and m["content"]]
    tools = tools_for(user.role)
    steps, proposals, extras = [], [], {}
    system = system_for(user, now().strftime("%A %d %B %Y %H:%M"))
    for _ in range(MAX_ITER):
        resp = llm.create(system=system, tools=tools, messages=msgs, max_tokens=2000)
        if resp.stop_reason != "tool_use":
            return {"reply": llm.text_of(resp) or "(no answer)", "steps": steps, "proposals": proposals,
                    "mode": "llm", **extras}
        msgs.append({"role": "assistant", "content": [b.model_dump() for b in resp.content]})
        results = []
        for b in resp.content:
            if getattr(b, "type", "") != "tool_use":
                continue
            result = run_tool(session, user, b.name, b.input)
            steps.append({"tool": b.name, "args": b.input, "error": result.get("error")})
            _collect(result, proposals, extras)
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": _short(result)})
        msgs.append({"role": "user", "content": results})
    return {"reply": "I stopped after 8 tool steps. Here is what I prepared so far.", "steps": steps,
            "proposals": proposals, "mode": "llm", **extras}


# ---------------- offline planner ----------------
def _guess_posting(session: Session, user: User, text: str) -> int | None:
    t = text.lower()
    m = re.search(r"posting\s*#?\s*(\d+)", t)
    if m:
        return int(m.group(1))
    rows = [p for p in session.exec(select(JobPosting).where(JobPosting.is_current == True)).all()  # noqa: E712
            if can_view_posting(session, user, p.root_id)]
    best, score = None, 0
    for p in rows:
        words = [w for w in re.findall(r"[a-z]+", p.title.lower()) if len(w) > 3]
        sc = sum(w in t for w in words)
        if sc > score:
            best, score = p.root_id, sc
    if best:
        return best
    if any(k in t for k in ("power bi", "banking", "bank", "sql", "data")):
        for p in rows:
            if "data" in p.title.lower():
                return p.root_id
    return None


def _evaluator_in(session: Session, text: str) -> User | None:
    for u in session.exec(select(User).where(User.role == "external_evaluator")).all():
        if u.name.split()[0].lower() in text.lower():
            return u
    return None


def _app_ids_in(session, user, text):
    ids = [int(x) for x in re.findall(r"#\s*(\d+)", text)]
    if ids:
        return ids
    from backend.auth import scoped_applications
    return [a.id for a in scoped_applications(session, user)
            if session.get(User, a.candidate_id).name.split()[0].lower() in text.lower()]


def _chat_offline(session: Session, user: User, messages: list[dict]) -> dict:
    text = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
    t = text.lower()
    steps, proposals, extras = [], [], {}

    def call(name, args):
        r = run_tool(session, user, name, args)
        steps.append({"tool": name, "args": args, "error": r.get("error")})
        _collect(r, proposals, extras)
        return r

    role = user.role
    if role == "internal_evaluator" and re.search(r"withdr|resched|replace|absent|drop|désist|desist|indispon|unavailable", t):
        ev = _evaluator_in(session, text)
        call("list_interviews", {"status": "WITHDRAWN"})
        plan = call("propose_reschedule", {"evaluator_id": ev.id} if ev else {})
        if not plan.get("items"):
            return _out("No upcoming interview needs to be rescheduled." + _unres(plan), steps, proposals, extras)
        res = call("reschedule_interviews", {"evaluator_id": ev.id} if ev else {})
        kept = sum(not i["slot_changed"] for i in plan["items"])
        lines = [f"- {i['candidate']}: {i['old_evaluator']} -> {i['evaluator']}, "
                 f"{'same slot ' + i['slot_start'][:16].replace('T', ' ') if not i['slot_changed'] else 'new slot ' + i['slot_start'][:16].replace('T', ' ') + ' (candidate must confirm)'}"
                 for i in plan["items"]]
        return _out(f"I prepared {len(plan['items'])} change(s); {kept} keep the candidate's confirmed time.\n" + "\n".join(lines)
                    + _unres(plan) + "\nProposal ready: please confirm.", steps, proposals, extras) if res.get("proposal_id") else _out(res.get("error", "No proposal"), steps, proposals, extras)

    if role == "internal_evaluator" and re.search(r"schedul|planif|organi[sz]|interview|entretien", t):
        pid = _guess_posting(session, user, text)
        if not pid:
            postings = call("list_postings", {})["postings"]
            counts = {p["posting_id"]: len(session.exec(select(Application).where(Application.posting_id == p["posting_id"], Application.status == "SHORTLISTED")).all()) for p in postings}
            pid = max(counts, key=counts.get) if counts and max(counts.values()) else None
        if not pid:
            return _out("No posting has shortlisted candidates to schedule.", steps, proposals, extras)
        apps = call("list_applications", {"posting_id": pid, "status": "SHORTLISTED"})
        versions = call("get_posting_versions", {"posting_id": pid})
        skills = next((v["must_have"] for v in versions.get("versions", []) if v["is_current"]), [])
        evs = call("find_evaluators", {"skills": skills})
        call("list_evaluator_availability", {})
        plan = call("propose_schedule", {"posting_id": pid})
        if not plan.get("items"):
            return _out(f"Nothing to schedule ({apps.get('count', 0)} shortlisted; already scheduled or no evaluator free)."
                        + "".join(f"\n- {u['candidate']}: {u['reason']}" for u in plan.get("unscheduled", [])), steps, proposals, extras)
        call("schedule_interviews", {"posting_id": pid})
        groups = "; ".join(f"{g['evaluator']} assesses {', '.join(g['skills'])}" for g in plan["evaluator_groups"])
        lines = [f"- {i['candidate']} with {i['evaluator']} ({', '.join(i['skills'])}) on {i['slot_start'][:16].replace('T', ' ')}"
                 + (f"  [{i['note']}]" if i.get("note") else "") for i in plan["items"]]
        notes = "".join(f"\n! {n}" for n in plan["notes"])
        uns = "".join(f"\n- Not scheduled: {u['candidate']} ({u['reason']})" for u in plan["unscheduled"])
        matched = ", ".join(f"{e['name']} ({', '.join(e['matches'])})" for e in evs["evaluators"] if e["matches"])
        return _out(f"Skills to assess (posting v{plan['posting_version']} must-have): {', '.join(skills)}.\n"
                    f"Qualified evaluators: {matched}.\nPlan: {groups}.\n" + "\n".join(lines) + notes + uns
                    + "\nProposal ready: confirm to send invitations. Interview questions will then be generated for each evaluator.",
                    steps, proposals, extras)

    if role in ("hr", "manager") and re.search(r"compar|diverg|points? to verify|avis|opinion|vérifier|verifier", t):
        ids = _app_ids_in(session, user, text)
        if not ids:
            sent = call("list_applications", {"status": "SENT_TO_HR"})["applications"]
            ids = [a["application_id"] for a in sent[:1]]
        if not ids:
            return _out("Tell me which application to compare (e.g. #12).", steps, proposals, extras)
        r = call("compare_evaluations", {"application_id": ids[0]})
        if r.get("error"):
            return _out(r["error"], steps, proposals, extras)
        return _out(f"{r['candidate']} [application #{r['application_id']}]\nDivergences:\n" +
                    ("\n".join(f"- {d}" for d in r["divergences"]) or "- none") +
                    "\nPoints to verify:\n" + "\n".join(f"- {p}" for p in r["points_to_verify"]), steps, proposals, extras)

    if role == "recruiter" and re.search(r"\breject|\brejet", t):
        ids = _app_ids_in(session, user, text)
        m = re.search(r"(?:because|reason|car|motif)\s*:?\s*(.+)", text, re.I)
        if not ids:
            return _out("Which application should I reject? (e.g. #12)", steps, proposals, extras)
        if not m:
            return _out("A rejection reason is mandatory. Please give it (e.g. 'reject #12 because ...').", steps, proposals, extras)
        r = call("reject", {"application_id": ids[0], "reason": m.group(1).strip()})
        return _out(r.get("error") or "Rejection proposal ready: please confirm.", steps, proposals, extras)

    if role == "recruiter" and re.search(r"shortlist|présélection|preselection|retenir", t):
        ids = _app_ids_in(session, user, text)
        if not ids:
            return _out("Which applications should I shortlist? Give ids (#12) or names.", steps, proposals, extras)
        r = call("shortlist", {"application_ids": ids, "comment": "Shortlisted via assistant"})
        return _out(r.get("error") or f"{r['summary']}: please confirm.", steps, proposals, extras)

    if role == "external_evaluator" and re.search(r"withdr|can't attend|cannot attend|désist|desist|urgence|emergency", t):
        r = call("withdraw_from_interviews", {"reason": text})
        return _out(r.get("error") or f"{r['summary']}. The coordinator and candidates will be notified once you confirm.", steps, proposals, extras)

    if role in ("recruiter", "hr", "external_evaluator"):
        pid = _guess_posting(session, user, text)
        r = call("search_resumes", {"query": text, "posting_id": pid} if pid else {"query": text})
        rel = [x for x in r["results"] if x["relevant"]]
        out = [f"Searched {r['searched']} resume(s) you can access; {len(rel)} match with real experience."]
        for x in rel[:8]:
            out.append(f"- {x['candidate']} [application #{x['application_id']}]: \"{x['quotes'][0] if x['quotes'] else ''}\"")
        excl = [x for x in r["results"] if not x["relevant"] and x["evidence_type"] == "training_only"]
        if excl:
            out.append("Excluded (training course only, no project experience): " +
                       ", ".join(f"{x['candidate']} [#{x['application_id']}]" for x in excl))
        return _out("\n".join(out), steps, proposals, extras)

    if role in ("manager", "hr", "internal_evaluator"):
        r = call("list_applications", {})
        by = {}
        for a in r["applications"]:
            by[a["status"]] = by.get(a["status"], 0) + 1
        return _out("Applications you can see by status: " + ", ".join(f"{k}: {v}" for k, v in sorted(by.items())), steps, proposals, extras)
    return _out("I can't help with that request.", steps, proposals, extras)


def _unres(plan):
    return "".join(f"\n- Unresolved: {u['candidate']} ({u['reason']})" for u in plan.get("unresolved", []))


def _out(reply, steps, proposals, extras):
    return {"reply": reply, "steps": steps, "proposals": proposals, "mode": "offline", **extras}

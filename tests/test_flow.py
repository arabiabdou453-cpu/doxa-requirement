"""QA: full 9-step flow, access control, invalid transitions, mandatory reasons, dual approval, version pins, AI."""
from sqlmodel import Session

from backend.db import engine
from backend.models import Application, User


def _posting_id(api, title):
    return next(p["id"] for p in api.get("/api/postings?size=100").json()["items"] if p["title"].startswith(title))


def _app_of(api, posting_id, name):
    items = api.get(f"/api/applications?posting_id={posting_id}&size=100").json()["items"]
    return next(a for a in items if a["candidate"]["name"].startswith(name))


def test_full_nine_steps(client, as_):
    nassim, samira, ines, karim = as_(client, "nassim"), as_(client, "samira"), as_(client, "ines"), as_(client, "karim")
    # 1. need
    r = nassim.post("/api/requests", {"title": "Account Manager Oran", "headcount": 2, "location": "Oran",
                                       "reason": "New contracts", "responsibilities": "B2B portfolio",
                                       "must_have": ["French", "English"], "nice_to_have": ["CRM"], "submit": True})
    assert r.status_code == 201 and r.json()["status"] == "SUBMITTED"
    rid = r.json()["id"]
    # 2. HR: needs info (not rejected) -> resubmit -> approve
    assert samira.act("request", rid, "needs_info", {"comment": "Start date?"}).json()["status"] == "NEEDS_INFO"
    assert nassim.act("request", rid, "resubmit", {"reason": "New contracts, start in March"}).json()["status"] == "SUBMITTED"
    assert samira.act("request", rid, "approve").json()["status"] == "APPROVED"
    # 3. posting v1 -> edit = v2
    p = ines.post("/api/postings", {"request_id": rid}).json()
    pid = p["id"]
    v2 = ines.post(f"/api/postings/{pid}/versions", {"content": p["content"] + "\nUpdated.", "change_note": "typo"}).json()
    assert v2["version"] == 2 and len(v2["versions"]) == 2 and v2["versions"][0]["is_current"] is False
    assert ines.act("posting", pid, "submit_hr").json()["status"] == "PENDING_HR"
    assert samira.act("posting", pid, "approve").json()["status"] == "APPROVED"
    # 4. strategy: publish blocked until HR approves it
    assert ines.act("posting", pid, "publish").status_code == 409
    s = ines.post("/api/strategies", {"posting_id": pid, "channels": ["LinkedIn"]}).json()
    assert samira.act("strategy", s["id"], "approve").json()["status"] == "APPROVED"
    assert ines.act("posting", pid, "publish").json()["status"] == "PUBLISHED"
    # 5-6. use the seeded Data Analyst applications for screening
    da = _posting_id(ines, "Data Analyst")
    apps = ines.get(f"/api/applications?posting_id={da}&status=RECEIVED&size=100").json()["items"]
    a1, a2 = apps[0]["id"], apps[1]["id"]
    assert ines.act("application", a1, "shortlist", {"comment": "good"}).json()["status"] == "SHORTLISTED"
    assert ines.act("application", a2, "reject", {}).status_code == 422  # reason mandatory
    assert ines.act("application", a2, "reject", {"reject_reason": "No SQL"}).json()["status"] == "REJECTED"
    # 7. schedule, candidate confirms, evaluator fills rubric pinned to the version
    slots = [x for x in karim.get("/api/availability").json() if not x["booked"]]
    mehdi_slot = next(x for x in slots if x["user_id"] == as_(client, "mehdi").user["id"])
    iv = karim.post("/api/interviews", {"application_id": a1, "evaluator_id": mehdi_slot["user_id"],
                                        "slot_start": mehdi_slot["slot_start"], "slot_end": mehdi_slot["slot_end"],
                                        "skills": ["SQL"]}).json()
    assert iv["status"] == "PROPOSED" and iv["posting_version"] == 1
    clash = karim.post("/api/interviews", {"application_id": a1, "evaluator_id": mehdi_slot["user_id"],
                                           "slot_start": mehdi_slot["slot_start"], "slot_end": mehdi_slot["slot_end"]})
    assert clash.status_code == 409
    with Session(engine) as ses:  # candidate of a1 is a generated (non-demo) user
        cand = ses.get(User, ses.get(Application, a1).candidate_id)
    r = client.post("/api/auth/login", json={"email": cand.email, "password": "demo"})
    hc = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.post(f"/api/entities/interview/{iv['id']}/actions/confirm", headers=hc, json={}).json()["status"] == "CONFIRMED"
    mehdi = as_(client, "mehdi")
    bad = mehdi.post(f"/api/interviews/{iv['id']}/evaluation", {"criteria_scores": {"Power BI": 4}, "comment": "ok", "overall": 4})
    assert bad.status_code == 422  # SQL was assigned: required
    ev = mehdi.post(f"/api/interviews/{iv['id']}/evaluation", {"criteria_scores": {"SQL": 4}, "comment": "Solid SQL", "overall": 4})
    assert ev.status_code == 201 and ev.json()["posting_version"] == 1
    # 8. summary to HR
    assert ines.get(f"/api/applications/{a1}").json()["status"] == "EVALUATED"
    assert ines.act("application", a1, "send_to_hr", {"summary": "Good SQL"}).json()["status"] == "SENT_TO_HR"
    # 9. dual approval
    out = samira.act("application", a1, "decide", {"verdict": "selected"}).json()
    assert out["status"] == "SENT_TO_HR" and out["decision_state"] == "PENDING_MANAGER"
    out = nassim.act("application", a1, "decide", {"verdict": "none"}).json()
    assert out["status"] == "SENT_TO_HR" and out["decision_state"] == "CONFLICT"
    out = nassim.act("application", a1, "decide", {"verdict": "selected", "comment": "OK after discussion"}).json()
    assert out["status"] == "DECIDED" and out["final_verdict"] == "selected"
    assert len(out["decisions"]) == 3  # append-only
    # audit: full recruitment history on one screen
    tl = samira.get(f"/api/recruitments/{rid}/timeline").json()
    assert {"request.create", "request.needs_info", "request.approve", "posting.revise", "strategy.propose"} <= {e["action"] for e in tl["events"]}


def test_access_rules(client, as_):
    mehdi, sarah, nassim, ines = as_(client, "mehdi"), as_(client, "sarah"), as_(client, "nassim"), as_(client, "ines")
    # external evaluator: only own open interviews; old recruitment (closed > 30 days) is gone
    ids = {a["id"] for a in mehdi.get("/api/applications").json()["items"]}
    titles = {a["posting"]["title"] for a in mehdi.get("/api/applications").json()["items"]}
    assert "Digital Marketing Officer" not in titles and ids
    old = _app_of(as_(client, "samira"), _posting_id(as_(client, "samira"), "Digital Marketing"), "Lina")
    assert mehdi.get(f"/api/applications/{old['id']}").status_code == 403
    da = _posting_id(ines, "Data Analyst")
    other = ines.get(f"/api/applications?posting_id={da}&status=RECEIVED").json()["items"][0]
    assert mehdi.get(f"/api/applications/{other['id']}").status_code == 403
    assert mehdi.get(f"/api/applications/{other['id']}/resume").status_code == 403
    # candidate: own applications only, no internal reasons
    mine = sarah.get("/api/applications").json()["items"]
    assert len(mine) == 2 and all(a["candidate"]["name"].startswith("Sarah") for a in mine)
    assert sarah.get(f"/api/applications/{other['id']}").status_code == 403
    assert "reject_reason" not in mine[0]
    # manager: never sees RECEIVED applications (not yet shortlisted)
    assert all(a["status"] != "RECEIVED" for a in nassim.get("/api/applications?size=200").json()["items"])
    # wrong role -> 403, wrong state -> 409
    req = nassim.get("/api/requests?status=SUBMITTED").json()["items"][0]
    assert nassim.act("request", req["id"], "approve").status_code == 403
    assert as_(client, "samira").act("request", req["id"], "resubmit").status_code == 403
    approved = nassim.get("/api/requests?status=APPROVED").json()["items"][0]
    assert as_(client, "samira").act("request", approved["id"], "approve").status_code == 409
    assert as_(client, "samira").act("request", req["id"], "reject", {"reject_reason": " "}).status_code == 422
    assert client.get("/api/requests").status_code == 401


def test_rag_separates_course_from_experience(client, as_):
    ines = as_(client, "ines")
    da = _posting_id(ines, "Data Analyst")
    out = ines.post("/api/ai/search", {"query": "banking projects with Power BI", "posting_id": da}).json()
    assert out["searched"] == 30 and out["relevant_count"] >= 5
    for r in out["results"]:
        if r["relevant"]:
            assert r["quotes"] and r["evidence_type"] == "project_experience"
    assert any(r["evidence_type"] == "training_only" for r in out["results"])
    # every quote is verbatim from the resume
    with Session(engine) as s:
        for r in out["results"]:
            text = s.get(Application, r["application_id"]).resume_text
            assert all(q in text for q in r["quotes"])
    # scoped: an external evaluator only searches resumes of their interviews
    assert as_(client, "mehdi").post("/api/ai/search", {"query": "Power BI banking"}).json()["searched"] <= 2


def test_ai_orchestration_and_reschedule(client, as_):
    karim, ines = as_(client, "karim"), as_(client, "ines")
    out = karim.post("/api/ai/chat", {"messages": [{"role": "user", "content": "Schedule interviews for the shortlisted Data Analyst candidates"}]}).json()
    assert out["proposals"], out
    tools = [s["tool"] for s in out["steps"]]
    assert tools[:2] == ["list_applications", "get_posting_versions"] and "schedule_interviews" in tools
    prop = out["proposals"][0]
    assert any("replaced by" in (i.get("note") or "") for i in prop["items"])  # Mehdi busy -> alternative
    before = ines.get("/api/applications?status=INTERVIEW_SCHEDULED&size=100").json()["total"]
    res = karim.post(f"/api/ai/confirm/{prop['proposal_id']}").json()
    assert res["status"] == "CONFIRMED" and all(r["ok"] for r in res["results"])
    assert karim.post(f"/api/ai/confirm/{prop['proposal_id']}").status_code == 409  # no double execution
    assert ines.get("/api/applications?status=INTERVIEW_SCHEDULED&size=100").json()["total"] > before
    iv = karim.get(f"/api/interviews/{res['results'][0]['interview_id']}").json()
    assert iv["questions"]
    # Mehdi withdraws -> candidates notified -> reschedule keeps Sarah's confirmed slot with Amel
    mehdi = as_(client, "mehdi")
    w = mehdi.post("/api/interviews/withdraw", {"posting_id": _posting_id(ines, "Account Manager"), "reason": "Client emergency"})
    assert w.status_code == 200
    sarah = as_(client, "sarah")
    assert any("may change" in n["message"] for n in sarah.get("/api/notifications").json()["items"])
    out = karim.post("/api/ai/chat", {"messages": [{"role": "user", "content": "Mehdi withdrew, reschedule his interviews"}]}).json()
    prop = out["proposals"][0]
    sarah_item = next(i for i in prop["items"] if i["candidate"].startswith("Sarah"))
    assert sarah_item["slot_changed"] is False
    res = karim.post(f"/api/ai/confirm/{prop['proposal_id']}").json()
    assert all(r["ok"] for r in res["results"]), res
    iv = karim.get(f"/api/interviews/{sarah_item['interview_id']}").json()
    assert iv["status"] == "CONFIRMED" and iv["evaluator"]["name"].startswith("Amel")


def test_hr_compare_points_to_verify(client, as_):
    samira = as_(client, "samira")
    am = _posting_id(samira, "Account Manager")
    y = _app_of(samira, am, "Yacine")
    assert y["status"] == "SENT_TO_HR" and y["decision_state"] == "PENDING_BOTH"
    c = samira.get(f"/api/applications/{y['id']}/compare").json()
    assert c["overall_gap"] >= 2 and c["divergences"]
    assert any("version" in p for p in c["points_to_verify"])
    assert any("did not assess" in p for p in c["points_to_verify"])
    assert any("must-have in v1" in p for p in c["points_to_verify"])
    # HR may request an extra evaluation: back to INTERVIEW_SCHEDULED
    out = samira.act("application", y["id"], "request_extra", {"comment": "Role-play with the manager present"}).json()
    assert out["status"] == "INTERVIEW_SCHEDULED"

"""Demo data (all fictional). History is replayed THROUGH workflow functions with a moved clock,
so the audit log, notifications and version pins are real, not hand-written.

Run: python -m backend.seed   (or POST /api/dev/reset, or the button on the login screen)
"""
import random
from datetime import datetime, timedelta

from sqlmodel import Session, select

from backend.auth import hash_password
from backend.clock import set_clock
from backend.db import UPLOAD_DIR, drop_all, engine, init_db
from backend.models import Application, Availability, Notification, User
from backend.resumes import FIRST, LAST, extract_text, make_pdf, make_resume
from backend.workflow import (advance, create_interview, create_posting, create_request, create_strategy, log,
                              request_id_of, submit_evaluation, submit_opinion)

DA_KINDS = ["A"] * 7 + ["B"] * 6 + ["C"] * 5 + ["D1"] * 4 + ["D2"] * 2 + ["E"] * 6

SARAH_CV = """Sarah Belkacem
Sales Representative | Oran, Algeria | sarah@doxa.dz
SUMMARY
Customer-focused sales representative, fluent in French and English.
EXPERIENCE
Sales Representative - Kenza Retail (2024-2025)
- Prospected and signed 22 new B2B accounts in Oran in one year.
- Managed the customer pipeline in HubSpot CRM and prepared weekly sales forecasts.
Sales Intern - Hoggar Logistics (2023)
- Prepared commercial offers in French and English for export clients.
EDUCATION
- Master in Marketing, University of Oran 2 (2023)
TRAINING & CERTIFICATIONS
- Negotiation techniques - 3-day workshop (2024)
SKILLS
Prospecting, negotiation, HubSpot CRM, Excel
LANGUAGES
Arabic, French (fluent), English (fluent, C1)"""

YACINE_CV = """Yacine Brahimi
Account Executive | Tlemcen, Algeria | yacine@doxa.dz
SUMMARY
Junior account executive with strong client relationship skills.
EXPERIENCE
Account Executive - Medina Food Industries (2024-2025)
- Managed 35 key accounts in the Tlemcen region and grew revenue by 15%.
- Ran product demos and negotiated annual contracts with distributors.
EDUCATION
- Master in International Trade, University of Tlemcen (2023)
TRAINING & CERTIFICATIONS
- Salesforce CRM - one-day introductory course (2024)
SKILLS
Key account management, negotiation, Excel
LANGUAGES
Arabic, French (fluent), English (B2)"""

LINA_CV = """Lina Cherif
B2B Sales Manager | Oran, Algeria | lina@doxa.dz
SUMMARY
Sales manager with 5 years of B2B experience in telecom and services.
EXPERIENCE
B2B Sales Manager - Oasis Telecom (2020-2025)
- Led a portfolio of 120 corporate clients and exceeded targets 4 years in a row.
- Administered the Salesforce CRM for a team of 8 account managers.
EDUCATION
- Master in Business Administration, ESC Algiers (2019)
TRAINING & CERTIFICATIONS
- Business English - C1 certificate (2021)
SKILLS
Salesforce CRM, B2B prospecting, team leadership
LANGUAGES
Arabic, French (fluent), English (fluent)"""


def _day(base: datetime, d: int, h: int = 10, m: int = 0) -> datetime:
    return (base + timedelta(days=d)).replace(hour=h, minute=m, second=0, microsecond=0)


def reset_and_seed() -> dict:
    set_clock(None)
    drop_all()
    init_db()
    for f in UPLOAD_DIR.glob("resume_*.pdf"):
        f.unlink()
    with Session(engine) as s:
        counts = seed(s)
    set_clock(None)
    return {"ok": True, **counts}


def seed(s: Session) -> dict:
    rng = random.Random(42)
    base = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    def at(d: int, h: int = 10):
        set_clock(_day(base, d, h))

    pw = hash_password("demo")

    def user(name, email, role, skills=None, demo=True):
        u = User(name=name, email=email, password_hash=pw, role=role, skills=skills or [], is_demo=demo)
        s.add(u)
        s.flush()
        return u

    samira = user("Samira Benali", "samira@doxa.dz", "hr")
    nassim = user("Nassim Haddad", "nassim@doxa.dz", "manager")
    ines = user("Inès Merabet", "ines@doxa.dz", "recruiter")
    karim = user("Karim Ould-Ali", "karim@doxa.dz", "internal_evaluator")
    mehdi = user("Mehdi Saidi", "mehdi@doxa.dz", "external_evaluator", ["SQL", "Python", "Software Architecture", "Data Modeling", "English"])
    amel = user("Amel Kaci", "amel@doxa.dz", "external_evaluator", ["Power BI", "Banking", "Data Analysis", "French", "English", "CRM"])
    rania = user("Rania Mokrani", "rania@doxa.dz", "external_evaluator", ["SQL", "Power BI", "Data Analysis", "French"], demo=False)
    sarah = user("Sarah Belkacem", "sarah@doxa.dz", "candidate")
    yacine = user("Yacine Brahimi", "yacine@doxa.dz", "candidate")
    lina = user("Lina Cherif", "lina@doxa.dz", "candidate")
    s.commit()

    names = [f"{f} {lname}" for f in FIRST for lname in LAST]
    rng.shuffle(names)

    def new_candidate():
        name = names.pop()
        return user(name, name.lower().replace(" ", ".") + "@mail.dz", "candidate", demo=False)

    def apply(posting_id, cand, text, d):
        at(d, 9)
        a = Application(posting_id=posting_id, candidate_id=cand.id, status="RECEIVED")
        s.add(a)
        s.flush()
        pdf = make_pdf(text)
        path = UPLOAD_DIR / f"resume_{a.id}.pdf"
        path.write_bytes(pdf)
        a.resume_path, a.resume_text = path.name, extract_text(pdf) or text
        log(s, cand, "application.received", "application", a.id, {"to": "RECEIVED"}, request_id_of(s, "application", a))
        s.commit()
        return a

    # Availability over the next 5 days (Mehdi is on a client mission on days 1-2).
    for ev, days, hours in ((mehdi, range(3, 6), (9, 10, 11, 14, 15, 16)), (amel, range(1, 6), (9, 10, 11)),
                            (rania, range(1, 6), (9, 10, 11, 14, 15, 16))):
        for d in days:
            for h in hours:
                s.add(Availability(user_id=ev.id, slot_start=_day(base, d, h), slot_end=_day(base, d, h + 1)))
    s.commit()

    # ---------- 1. Account Managers (Oran/Tlemcen): full history, decision pending ----------
    at(-40)
    r_am = create_request(s, nassim, {
        "title": "Account Manager (Oran/Tlemcen)", "headcount": 3, "location": "Oran (2), Tlemcen (1)",
        "reason": "Two new contracts signed in the West; team must be reinforced before next quarter.",
        "responsibilities": "Develop and retain a portfolio of B2B clients; negotiate contracts; report weekly in the CRM.",
        "must_have": ["French", "English", "3y experience"], "nice_to_have": ["CRM"]})
    advance(s, "request", r_am, "submit", nassim)
    at(-39)
    advance(s, "request", r_am, "needs_info", samira, {"comment": "Please split positions by city and confirm the start date."})
    at(-38)
    advance(s, "request", r_am, "resubmit", nassim, {"location": "Oran (2), Tlemcen (1)",
                                                      "reason": "Two new contracts signed in the West (start next quarter)."})
    at(-37)
    advance(s, "request", r_am, "approve", samira)
    at(-36)
    p_am = create_posting(s, ines, r_am.id)
    advance(s, "posting", p_am, "submit_hr", ines)
    at(-35)
    advance(s, "posting", p_am, "approve", samira)
    st = create_strategy(s, ines, p_am.root_id, ["Internal posting", "Job boards", "LinkedIn"], "Western Algeria focus.")
    at(-34)
    advance(s, "strategy", st, "approve", samira)
    advance(s, "posting", p_am, "publish", ines)
    am_root = p_am.root_id

    a_yacine = apply(am_root, yacine, YACINE_CV, -30)
    a_sarah = apply(am_root, sarah, SARAH_CV, -29)
    apply(am_root, lina, LINA_CV, -29)
    extra_am = [apply(am_root, new_candidate(), make_resume(rng, "E", "", ""), -28) for _ in range(2)]
    at(-26)
    advance(s, "application", extra_am[0], "reject", ines, {"reject_reason": "No B2B sales experience; English level below B1."})
    at(-25)
    advance(s, "application", a_yacine, "shortlist", ines, {"comment": "Strong key-account results, fluent French."})
    at(-24)
    iv_y1 = create_interview(s, karim, a_yacine.id, amel.id, _day(base, -20, 10), _day(base, -20, 11), "role_play", ["French", "CRM"], force=True)
    iv_y2 = create_interview(s, karim, a_yacine.id, mehdi.id, _day(base, -20, 14), _day(base, -20, 15), "technical", ["English", "3y experience"], force=True)
    at(-22)
    advance(s, "interview", iv_y1, "confirm", yacine)
    advance(s, "interview", iv_y2, "confirm", yacine)
    at(-20, 12)
    submit_evaluation(s, amel, iv_y1.id, {"French": 5, "CRM": 5, "English": 4}, "Excellent reasoning in the CRM role-play: "
                      "structured discovery questions, clear follow-up plan. Learns tools fast.", 5)
    at(-20, 16)
    submit_evaluation(s, mehdi, iv_y2.id, {"English": 4, "3y experience": 2}, "Good spoken English. Only about one year "
                      "of real field experience, below the 3-year requirement of this version.", 4)
    at(-18)  # the posting changes DURING the recruitment: versions keep it auditable
    p_am2 = advance(s, "posting", p_am, "revise", ines, {
        "content": p_am.content.replace("Must have (on arrival): French, English, 3y experience",
                                        "Must have (on arrival): French, English").replace(
            "Nice to have (can be learned after hiring): CRM", "Nice to have (can be learned after hiring): CRM, 3y experience"),
        "must_have": ["French", "English"], "nice_to_have": ["CRM", "3y experience"],
        "change_note": "Manager: CRM and 3 years of experience can be learned; moved to nice-to-have."})
    advance(s, "posting", p_am2, "submit_hr", ines)
    at(-17)
    advance(s, "posting", p_am2, "approve", samira)
    advance(s, "posting", p_am2, "publish", ines)
    at(-16)
    submit_opinion(s, nassim, a_yacine.id, {"French": 4, "English": 3, "CRM": 2, "3y experience": 1},
                   "Not convinced: one year of field sales only and he never used our CRM. Risky for a key region.", 2)
    at(-15)
    advance(s, "application", a_yacine, "send_to_hr", ines, {"summary": "Yacine: evaluators very positive (role-play 5/5, "
            "English 4/5). Manager unfavourable (experience, CRM). Note: evaluations were done on posting v1, "
            "the manager used v2 where experience and CRM are nice-to-have."})

    at(-10)
    advance(s, "application", a_sarah, "shortlist", ines, {"comment": "Fluent French/English, CRM pipeline experience."})
    at(-3)
    iv_s1 = create_interview(s, karim, a_sarah.id, mehdi.id, _day(base, 3, 10), _day(base, 3, 11), "technical", ["English"])
    create_interview(s, karim, a_sarah.id, amel.id, _day(base, 4, 11), _day(base, 4, 12), "role_play", ["French", "CRM"])
    at(-2)
    advance(s, "interview", iv_s1, "confirm", sarah)

    # ---------- 2. Data Analyst: ~30 resumes for the RAG demo ----------
    at(-15)
    r_da = create_request(s, nassim, {
        "title": "Data Analyst", "headcount": 1, "location": "Algiers",
        "reason": "New banking clients need reporting and dashboards.",
        "responsibilities": "Build Power BI dashboards and SQL datasets for banking clients; present insights.",
        "must_have": ["SQL", "Power BI", "Banking"], "nice_to_have": ["Python", "Statistics"]})
    advance(s, "request", r_da, "submit", nassim)
    at(-14)
    advance(s, "request", r_da, "approve", samira)
    at(-13)
    p_da = create_posting(s, ines, r_da.id)
    advance(s, "posting", p_da, "submit_hr", ines)
    at(-12)
    advance(s, "posting", p_da, "approve", samira)
    st2 = create_strategy(s, ines, p_da.root_id, ["Internal posting", "Job boards", "Specialised recruitment firm"],
                          "Hard-to-find profile: banking + Power BI.")
    advance(s, "strategy", st2, "approve", samira)
    at(-11)
    advance(s, "posting", p_da, "publish", ines)
    kinds = DA_KINDS[:]
    rng.shuffle(kinds)
    da_apps = []
    for i, k in enumerate(kinds):
        c = new_candidate()
        da_apps.append((k, apply(p_da.root_id, c, make_resume(rng, k, c.name, c.email), -10 + i // 4)))
    at(-1)
    for k, a in [x for x in da_apps if x[0] == "A"][:3]:
        advance(s, "application", a, "shortlist", ines, {"comment": "Banking + Power BI project experience."})

    # ---------- 3. Communications Officer: Sarah's second application (still under review) ----------
    at(-9)
    r_co = create_request(s, nassim, {"title": "Communications Officer", "headcount": 1, "location": "Algiers",
                                      "reason": "Replacement after a departure.", "responsibilities": "Internal and external communication, social media.",
                                      "must_have": ["French", "Writing"], "nice_to_have": ["Canva"]})
    advance(s, "request", r_co, "submit", nassim)
    advance(s, "request", r_co, "approve", samira)
    at(-8)
    p_co = create_posting(s, ines, r_co.id)
    advance(s, "posting", p_co, "submit_hr", ines)
    advance(s, "posting", p_co, "approve", samira)
    st3 = create_strategy(s, ines, p_co.root_id, ["Internal posting", "LinkedIn"])
    advance(s, "strategy", st3, "approve", samira)
    advance(s, "posting", p_co, "publish", ines)
    apply(p_co.root_id, sarah, SARAH_CV.replace("Sales Representative |", "Communications & Sales |"), -6)
    apply(p_co.root_id, new_candidate(), make_resume(rng, "E", "", ""), -5)

    # ---------- 4. Old recruitment (closed > 30 days): evaluator access must be gone ----------
    at(-120)
    r_old = create_request(s, nassim, {"title": "Digital Marketing Officer", "headcount": 1, "location": "Algiers",
                                       "reason": "New product launch.", "responsibilities": "Run digital campaigns.",
                                       "must_have": ["Digital marketing", "English"], "nice_to_have": []})
    advance(s, "request", r_old, "submit", nassim)
    advance(s, "request", r_old, "approve", samira)
    p_old = create_posting(s, ines, r_old.id)
    advance(s, "posting", p_old, "submit_hr", ines)
    advance(s, "posting", p_old, "approve", samira)
    st4 = create_strategy(s, ines, p_old.root_id, ["Job boards"])
    advance(s, "strategy", st4, "approve", samira)
    advance(s, "posting", p_old, "publish", ines)
    a_old = apply(p_old.root_id, lina, LINA_CV, -110)
    at(-100)
    advance(s, "application", a_old, "shortlist", ines)
    iv_old = create_interview(s, karim, a_old.id, mehdi.id, _day(base, -60, 10), _day(base, -60, 11), "technical", ["English"], force=True)
    at(-62)
    advance(s, "interview", iv_old, "confirm", lina)
    at(-60, 12)
    submit_evaluation(s, mehdi, iv_old.id, {"English": 4, "Digital marketing": 2}, "Fluent English, little digital marketing practice.", 3)
    at(-58)
    advance(s, "application", a_old, "send_to_hr", ines, {"summary": "Profile closer to B2B sales than digital marketing."})
    at(-56)
    advance(s, "application", a_old, "decide", samira, {"verdict": "none", "comment": "Not the right profile."})
    advance(s, "application", a_old, "decide", nassim, {"verdict": "none", "comment": "Agreed."})

    # ---------- 5. Requests in every state for the HR queue ----------
    at(-8)
    r_rej = create_request(s, nassim, {"title": "HR Intern", "headcount": 1, "location": "Algiers", "reason": "Help during peak season.",
                                       "responsibilities": "Administrative support.", "must_have": ["Excel"]})
    advance(s, "request", r_rej, "submit", nassim)
    advance(s, "request", r_rej, "reject", samira, {"reject_reason": "No budget this quarter; resubmit in Q2."})
    at(-5)
    r_ni = create_request(s, nassim, {"title": "Customer Support Agent", "headcount": 2, "location": "Oran",
                                      "reason": "Workload increase.", "responsibilities": "Answer customer calls and emails.",
                                      "must_have": ["French"]})
    advance(s, "request", r_ni, "submit", nassim)
    advance(s, "request", r_ni, "needs_info", samira, {"comment": "Which shifts? Permanent or fixed-term contract?"})
    at(-1)
    r_sub = create_request(s, nassim, {"title": "Senior Sales Representative", "headcount": 1, "location": "Tlemcen",
                                       "reason": "Departure of a senior sales rep.", "responsibilities": "Manage key accounts in Tlemcen.",
                                       "must_have": ["French", "Negotiation"], "nice_to_have": ["CRM"]})
    advance(s, "request", r_sub, "submit", nassim)

    set_clock(None)
    cutoff = base - timedelta(days=3)
    for n in s.exec(select(Notification)).all():
        if n.ts < cutoff:
            n.read = True
            s.add(n)
    s.commit()
    return {"users": len(s.exec(select(User)).all()), "applications": len(s.exec(select(Application)).all())}


if __name__ == "__main__":
    print(reset_and_seed())

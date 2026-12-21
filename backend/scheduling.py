"""Availability + schedule planning. Pure reads: nothing here writes to the DB.

Used by the interviews router (manual scheduling checks) and by the AI tools (plans that
become proposals, executed later through workflow.advance).
"""
from datetime import datetime

from sqlmodel import Session, select

from backend.auth import ACTIVE_IV, current_posting
from backend.clock import now
from backend.models import Application, Availability, Interview, User


def overlaps(a0: datetime, a1: datetime, b0: datetime, b1: datetime) -> bool:
    return a0 < b1 and b0 < a1


def skill_match(user_skills: list[str], skill: str) -> bool:
    s = skill.strip().lower()
    return any(s in u.lower() or u.lower() in s for u in (user_skills or []))


def evaluators(session: Session) -> list[User]:
    return session.exec(select(User).where(User.role == "external_evaluator").order_by(User.id)).all()


def _active_ivs(session: Session, *, evaluator_id=None, candidate_id=None, exclude: set | None = None):
    stmt = select(Interview).where(Interview.status.in_(ACTIVE_IV))
    if evaluator_id:
        stmt = stmt.where(Interview.evaluator_id == evaluator_id)
    rows = session.exec(stmt).all()
    if candidate_id:
        rows = [iv for iv in rows if session.get(Application, iv.application_id).candidate_id == candidate_id]
    return [iv for iv in rows if not exclude or iv.id not in exclude]


def check_slot(session: Session, evaluator_id: int, candidate_id: int, start: datetime, end: datetime,
               exclude: set | None = None) -> str | None:
    """Return None if the slot works for evaluator and candidate, else a human-readable reason."""
    if end <= start:
        return "End must be after start"
    covered = session.exec(
        select(Availability).where(
            Availability.user_id == evaluator_id, Availability.slot_start <= start, Availability.slot_end >= end
        )
    ).first()
    if not covered:
        return "Evaluator is not available at that time"
    for iv in _active_ivs(session, evaluator_id=evaluator_id, exclude=exclude):
        if overlaps(start, end, iv.slot_start, iv.slot_end):
            return f"Evaluator already has interview #{iv.id} at that time"
    for iv in _active_ivs(session, candidate_id=candidate_id, exclude=exclude):
        if overlaps(start, end, iv.slot_start, iv.slot_end):
            return f"Candidate already has interview #{iv.id} at that time"
    return None


def availability(session: Session, evaluator_id: int | None = None, after: datetime | None = None) -> list[dict]:
    after = after or now()
    stmt = select(Availability).where(Availability.slot_start >= after).order_by(Availability.slot_start)
    if evaluator_id:
        stmt = stmt.where(Availability.user_id == evaluator_id)
    booked = _active_ivs(session)
    out = []
    for s in session.exec(stmt).all():
        hit = next((iv for iv in booked if iv.evaluator_id == s.user_id and overlaps(s.slot_start, s.slot_end, iv.slot_start, iv.slot_end)), None)
        out.append({"id": s.id, "user_id": s.user_id, "slot_start": s.slot_start, "slot_end": s.slot_end,
                    "booked": hit is not None, "interview_id": hit.id if hit else None})
    return out


def _free_slots(session: Session, evaluator_id: int, taken: list[tuple], exclude: set | None = None):
    busy = [(iv.slot_start, iv.slot_end) for iv in _active_ivs(session, evaluator_id=evaluator_id, exclude=exclude)]
    busy += [(a, b) for (ev, a, b) in taken if ev == evaluator_id]
    slots = session.exec(
        select(Availability).where(Availability.user_id == evaluator_id, Availability.slot_start > now())
        .order_by(Availability.slot_start)
    ).all()
    return [s for s in slots if not any(overlaps(s.slot_start, s.slot_end, a, b) for a, b in busy)]


def _cand_busy(session, candidate_id, planned, exclude=None):
    busy = [(iv.slot_start, iv.slot_end) for iv in _active_ivs(session, candidate_id=candidate_id, exclude=exclude)]
    return busy + [(a, b) for (c, a, b) in planned if c == candidate_id]


def _pick(session, ev_id, candidate_id, taken, planned_cand, exclude=None):
    cbusy = _cand_busy(session, candidate_id, planned_cand, exclude)
    for s in _free_slots(session, ev_id, taken, exclude):
        if not any(overlaps(s.slot_start, s.slot_end, a, b) for a, b in cbusy):
            return s
    return None


def skill_groups(session: Session, skills: list[str]):
    """Greedy cover: fewest evaluators covering the posting's must-have skills."""
    evs = evaluators(session)
    remaining, groups = list(skills), []
    while remaining:
        best = max(evs, key=lambda e: (sum(skill_match(e.skills, s) for s in remaining), -e.id), default=None)
        covered = [s for s in remaining if best and skill_match(best.skills, s)]
        if not covered:
            break
        groups.append((best, covered))
        remaining = [s for s in remaining if s not in covered]
    return groups, remaining


def plan_schedule(session: Session, posting_id: int, application_ids: list[int] | None = None) -> dict:
    posting = current_posting(session, posting_id)
    if not posting:
        return {"error": f"Posting {posting_id} not found"}
    apps = session.exec(select(Application).where(Application.posting_id == posting_id)).all()
    pending = []
    for a in apps:
        if application_ids and a.id not in application_ids:
            continue
        active = [iv for iv in session.exec(select(Interview).where(Interview.application_id == a.id)).all()
                  if iv.status in ACTIVE_IV]
        if a.status == "SHORTLISTED" or (a.status == "INTERVIEW_SCHEDULED" and not active):
            pending.append(a)
    skills = posting.must_have or []
    groups, uncovered = skill_groups(session, skills)
    items, unscheduled, notes, taken, planned_cand = [], [], [], [], []
    if uncovered:
        notes.append(f"No evaluator has these skills: {', '.join(uncovered)} (not assessed)")
    for a in pending:
        cand = session.get(User, a.candidate_id)
        for ev, sk in groups:
            # Default evaluator first; any other evaluator with ALL the group's skills who is free sooner wins.
            first = _pick(session, ev.id, a.candidate_id, taken, planned_cand)
            chosen_ev, slot, note = ev, first, None
            for alt in evaluators(session):
                if alt.id == ev.id or not all(skill_match(alt.skills, s) for s in sk):
                    continue
                alt_slot = _pick(session, alt.id, a.candidate_id, taken, planned_cand)
                if alt_slot and (slot is None or alt_slot.slot_start < slot.slot_start):
                    chosen_ev, slot = alt, alt_slot
            if chosen_ev.id != ev.id:
                when = first.slot_start.strftime("%a %d %b %H:%M") if first else None
                note = (f"{ev.name} not available before {when}" if when else f"{ev.name} has no free slot") + \
                    f": replaced by {chosen_ev.name} ({slot.slot_start.strftime('%a %d %b %H:%M')})"
            if not slot:
                unscheduled.append({"application_id": a.id, "candidate": cand.name, "skills": sk,
                                    "reason": f"No evaluator with {', '.join(sk)} is free in the next days"})
                continue
            taken.append((chosen_ev.id, slot.slot_start, slot.slot_end))
            planned_cand.append((a.candidate_id, slot.slot_start, slot.slot_end))
            if note:
                notes.append(f"{cand.name}: {note}")
            items.append({"application_id": a.id, "candidate": cand.name, "evaluator_id": chosen_ev.id,
                          "evaluator": chosen_ev.name, "skills": sk, "kind": "technical",
                          "slot_start": slot.slot_start.isoformat(), "slot_end": slot.slot_end.isoformat(),
                          "note": note})
    return {"posting_id": posting_id, "posting_version": posting.version, "skills": skills,
            "evaluator_groups": [{"evaluator_id": e.id, "evaluator": e.name, "skills": s} for e, s in groups],
            "items": items, "unscheduled": unscheduled, "notes": notes,
            "pending_applications": len(pending)}


def affected_interviews(session: Session, evaluator_id: int) -> list[Interview]:
    rows = session.exec(select(Interview).where(Interview.evaluator_id == evaluator_id)).all()
    return [iv for iv in rows if iv.status in ACTIVE_IV + ("WITHDRAWN",) and iv.slot_start > now()]


def plan_reschedule(session: Session, interview_ids: list[int]) -> dict:
    """Replace the evaluator, keeping the candidate's slot when possible (no new confirmation needed)."""
    items, unresolved, taken, planned_cand = [], [], [], []
    ids = set(interview_ids)
    for iv in sorted((session.get(Interview, i) for i in interview_ids), key=lambda x: x.slot_start):
        a = session.get(Application, iv.application_id)
        cand = session.get(User, a.candidate_id)
        old = session.get(User, iv.evaluator_id)
        capable = [e for e in evaluators(session)
                   if e.id != iv.evaluator_id and all(skill_match(e.skills, s) for s in (iv.skills or []))]
        choice = None
        for e in capable:  # 1) same slot, other evaluator
            if any(t[0] == e.id and overlaps(iv.slot_start, iv.slot_end, t[1], t[2]) for t in taken):
                continue
            if check_slot(session, e.id, a.candidate_id, iv.slot_start, iv.slot_end, exclude=ids) is None:
                choice = (e, iv.slot_start, iv.slot_end, False)
                break
        if not choice:  # 2) earliest new slot with any capable evaluator
            best = None
            for e in capable:
                s = _pick(session, e.id, a.candidate_id, taken, planned_cand, exclude=ids)
                if s and (best is None or s.slot_start < best[1]):
                    best = (e, s.slot_start, s.slot_end, True)
            choice = best
        if not choice:
            unresolved.append({"interview_id": iv.id, "candidate": cand.name,
                               "reason": "No evaluator with the required skills is available"})
            continue
        e, s0, s1, moved = choice
        taken.append((e.id, s0, s1))
        planned_cand.append((a.candidate_id, s0, s1))
        items.append({"interview_id": iv.id, "application_id": a.id, "candidate": cand.name,
                      "old_evaluator": old.name, "evaluator_id": e.id, "evaluator": e.name,
                      "skills": iv.skills, "old_slot": iv.slot_start.isoformat(),
                      "slot_start": s0.isoformat(), "slot_end": s1.isoformat(), "slot_changed": moved,
                      "note": "New time: candidate must confirm again" if moved else "Same time slot kept"})
    return {"items": items, "unresolved": unresolved}

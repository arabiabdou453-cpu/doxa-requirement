"""RAG over resumes (AGENTS.md 7.A).

Retrieval: line-preserving chunks (~220 words) + in-memory TF-IDF cosine (the documented ChromaDB
fallback: no extra dependency, no model download). Retrieval is permission-scoped BEFORE anything
reaches the LLM: only applications returned by auth.scoped_applications are indexed for the query.

Judging: the LLM decides per candidate, citing exact quotes; every quote is verified verbatim
against the resume, unverifiable claims are dropped. Without an API key a deterministic judge
(section-aware: project experience vs training course vs skill keyword) gives the same contract.
"""
import math
import re
from collections import Counter

from sqlmodel import Session

from backend.ai import llm
from backend.ai.prompts import JUDGE_SYSTEM
from backend.auth import current_posting, scoped_applications
from backend.models import User

STOP = set("""a an the and or of in on at to for with by from as is are was were be been this that these those who which
have has had having do does did not no yes i we you they he she it its our their my your candidates candidate find
looking look search show me list people person profile profiles resume resumes cv worked work working experience
experienced previously previous proficient proficiency skills skill knowledge good strong some any all also project
projects sector domain""".split())

CONCEPTS = {
    "banking": ["banking", "bank", "banque", "credit risk", "loan", "retail banking", "financial institution", "fintech"],
    "power bi": ["power bi", "powerbi", "dax", "power query"],
    "sql": ["sql", "postgresql", "oracle", "mysql", "t-sql"],
    "python": ["python", "pandas"],
    "tableau": ["tableau"],
    "excel": ["excel", "vba"],
    "crm": ["crm", "salesforce", "hubspot"],
    "english": ["english"],
    "french": ["french"],
    "data analysis": ["data analysis", "data analyst", "analytics"],
    "machine learning": ["machine learning", "ml model", "scikit"],
    "telecom": ["telecom", "mobile operator"],
    "insurance": ["insurance"],
}
SECTION_KINDS = {"experience": "experience", "professional experience": "experience", "projects": "experience",
                 "work history": "experience", "training": "training", "training & certifications": "training",
                 "certifications": "training", "courses": "training", "education": "education",
                 "skills": "skills", "summary": "summary", "languages": "skills", "profile": "summary"}
COURSE_CUES = re.compile(r"\b(course|training|workshop|bootcamp|webinar|certificat\w*|mooc|introduction to|2-day|two-day|one-day|1-day|3-day|online class)\b", re.I)


def tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9+#]+", text.lower()) if t not in STOP and len(t) > 1]


def chunk_resume(text: str, size: int = 220) -> list[str]:
    chunks, cur, n = [], [], 0
    for line in text.splitlines():
        w = len(line.split())
        if cur and n + w > size:
            chunks.append("\n".join(cur))
            cur, n = cur[-2:], sum(len(x.split()) for x in cur[-2:])  # small overlap
        cur.append(line)
        n += w
    if cur:
        chunks.append("\n".join(cur))
    return [c for c in chunks if c.strip()]


def query_concepts(query: str) -> list[tuple[str, list[str]]]:
    q = query.lower()
    found = [(name, syns) for name, syns in CONCEPTS.items() if any(s in q for s in [name] + syns)]
    covered = " ".join(s for _, syns in found for s in syns + [_])
    for tok in tokenize(query):
        if tok not in covered and len(tok) > 3:
            found.append((tok, [tok]))
    return found


def _tfidf(docs: list[list[str]]):
    df = Counter()
    for d in docs:
        df.update(set(d))
    n = len(docs)
    idf = {t: math.log((1 + n) / (1 + c)) + 1 for t, c in df.items()}

    def vec(tokens):
        tf = Counter(tokens)
        v = {t: (1 + math.log(c)) * idf.get(t, math.log(1 + n) + 1) for t, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norm for t, x in v.items()}
    return vec


def _cos(a: dict, b: dict) -> float:
    return sum(x * b.get(t, 0.0) for t, x in a.items())


def retrieve(session: Session, user: User, query: str, posting_id: int | None, top: int = 12, k: int = 3) -> list[dict]:
    apps = [a for a in scoped_applications(session, user, posting_id) if a.resume_text]
    chunks = [(a, c) for a in apps for c in chunk_resume(a.resume_text)]
    if not chunks:
        return []
    docs = [tokenize(c) for _, c in chunks]
    vec = _tfidf(docs)
    expanded = query + " " + " ".join(" ".join(syns) for _, syns in query_concepts(query))
    qv = vec(tokenize(expanded))
    per_app: dict[int, list] = {}
    for (a, c), d in zip(chunks, docs):
        per_app.setdefault(a.id, []).append((_cos(qv, vec(d)), c, a))
    ranked = []
    for aid, lst in per_app.items():
        lst.sort(key=lambda x: -x[0])
        score = lst[0][0] + 0.3 * (lst[1][0] if len(lst) > 1 else 0)
        a = lst[0][2]
        ranked.append({"application_id": aid, "candidate_id": a.candidate_id, "score": round(score, 4),
                       "chunks": [c for _, c, _ in lst[:k]], "resume_text": a.resume_text, "status": a.status})
    ranked.sort(key=lambda r: -r["score"])
    return [r for r in ranked if r["score"] > 0][:top]


# ---------- deterministic judge ----------
def classify_lines(text: str) -> list[tuple[str, str]]:
    kind, out = "summary", []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        key = line.lower().rstrip(":")
        if line.isupper() and key in SECTION_KINDS:
            kind = SECTION_KINDS[key]
            continue
        k = "training" if COURSE_CUES.search(line) else kind
        out.append((k, line.lstrip("-* ").strip()))
    return out


def judge_heuristic(query: str, cand: dict) -> dict:
    concepts = query_concepts(query)
    lines = classify_lines(cand["resume_text"])
    parts, quotes, strong = [], [], 0
    for name, syns in concepts:
        hits = [(k, ln) for k, ln in lines if any(re.search(r"\b" + re.escape(s) + r"\b", ln, re.I) for s in syns)]
        exp = [ln for k, ln in hits if k == "experience"]
        course = [ln for k, ln in hits if k == "training"]
        weak = [ln for k, ln in hits if k in ("skills", "summary", "education")]
        if exp:
            strong += 1
            quotes.append(exp[0])
            parts.append(f"{name}: real project experience")
        elif course:
            quotes.append(course[0])
            parts.append(f"{name}: only a short training course, no project experience")
        elif weak:
            parts.append(f"{name}: listed as a keyword only, no project evidence")
        else:
            parts.append(f"{name}: not found")
    relevant = bool(concepts) and strong == len(concepts)
    evidence = "project_experience" if relevant else (
        "training_only" if any("training course" in p for p in parts) else ("mention_only" if any("keyword" in p for p in parts) else "none"))
    return {"application_id": cand["application_id"], "relevant": relevant, "evidence_type": evidence,
            "reasoning": "; ".join(parts) + ".", "quotes": quotes[:4]}


# ---------- LLM judge ----------
JUDGE_SCHEMA = {
    "type": "object",
    "properties": {"judgements": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "application_id": {"type": "integer"},
            "relevant": {"type": "boolean"},
            "evidence_type": {"type": "string", "enum": ["project_experience", "training_only", "mention_only", "none"]},
            "reasoning": {"type": "string"},
            "quotes": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["application_id", "relevant", "evidence_type", "reasoning", "quotes"]}}},
    "required": ["judgements"],
}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def verify_quotes(quotes: list[str], resume: str) -> list[str]:
    body = _norm(resume)
    return [q for q in quotes if q and _norm(q.strip('"').lstrip("-* ")) in body]


def judge_llm(query: str, cands: list[dict]) -> list[dict]:
    blocks = []
    for c in cands:
        excerpt = "\n---\n".join(c["chunks"])
        blocks.append(f"<resume application_id=\"{c['application_id']}\">\n{excerpt}\n</resume>")
    prompt = f"Recruiter query: {query}\n\nResume excerpts (retrieved):\n\n" + "\n\n".join(blocks)
    out = llm.forced_tool(JUDGE_SYSTEM, prompt, "submit_judgements", JUDGE_SCHEMA)
    by_id = {c["application_id"]: c for c in cands}
    results = []
    for j in out.get("judgements", []):
        c = by_id.get(j.get("application_id"))
        if not c:
            continue  # never trust an id the retrieval did not return
        ok = verify_quotes(j.get("quotes", []), c["resume_text"])
        dropped = len(j.get("quotes", [])) - len(ok)
        reasoning = j.get("reasoning", "")
        relevant = bool(j.get("relevant"))
        if relevant and not ok:
            relevant, reasoning = False, reasoning + " (Marked not relevant: no verifiable quote in the resume.)"
        if dropped:
            reasoning += f" ({dropped} unverifiable quote(s) removed.)"
        results.append({"application_id": c["application_id"], "relevant": relevant,
                        "evidence_type": j.get("evidence_type", "none"), "reasoning": reasoning, "quotes": ok})
    seen = {r["application_id"] for r in results}
    results += [judge_heuristic(query, c) for c in cands if c["application_id"] not in seen]
    return results


def search_resumes(session: Session, user: User, query: str, posting_id: int | None = None) -> dict:
    cands = retrieve(session, user, query, posting_id)
    scope = len(scoped_applications(session, user, posting_id))
    mode, warning = "heuristic", None
    if cands and llm.available():
        try:
            judged = judge_llm(query, cands)
            mode = "llm"
        except Exception as e:  # graceful: keep working with the deterministic judge
            judged, warning = [judge_heuristic(query, c) for c in cands], f"AI judge unavailable ({type(e).__name__}); deterministic judge used."
    else:
        judged = [judge_heuristic(query, c) for c in cands]
        if not llm.available():
            warning = "No ANTHROPIC_API_KEY: deterministic judge used (same rules, no LLM)."
    meta = {c["application_id"]: c for c in cands}
    results = []
    for j in judged:
        c = meta[j["application_id"]]
        cand_user = session.get(User, c["candidate_id"])
        results.append(j | {"candidate": cand_user.name if cand_user else "", "score": c["score"], "status": c["status"]})
    results.sort(key=lambda r: (not r["relevant"], -r["score"]))
    posting = current_posting(session, posting_id) if posting_id else None
    return {"query": query, "posting": {"id": posting_id, "title": posting.title} if posting else None,
            "searched": scope, "judged": len(results), "mode": mode, "warning": warning,
            "relevant_count": sum(r["relevant"] for r in results), "results": results}

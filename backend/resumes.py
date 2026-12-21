"""Fake resume generator + minimal PDF writer (seed only; every person and company here is fictional)."""
import random
from io import BytesIO

from pypdf import PdfReader

FIRST = ["Amine", "Walid", "Nadia", "Sofiane", "Imane", "Rachid", "Meriem", "Karima", "Farid", "Leila", "Hichem",
         "Samia", "Omar", "Asma", "Bilal", "Dalila", "Fethi", "Hanane", "Islam", "Kenza", "Lotfi", "Malika", "Nabil",
         "Ouarda", "Riad", "Selma", "Tarek", "Wassila", "Youcef", "Zineb", "Adel", "Chahra", "Djamel", "Feriel"]
LAST = ["Bouzid", "Hamidi", "Mansouri", "Rahmani", "Taleb", "Zerrouki", "Belhadj", "Cherifi", "Djebbar", "Ferhat",
        "Guerfi", "Hadjadj", "Kaddour", "Laib", "Meziane", "Nouri", "Oukaci", "Saadi", "Tebboune", "Yahiaoui",
        "Ziani", "Amrani", "Benamar", "Chaouch", "Dahmani", "Fellah", "Ghezal", "Haddouche", "Khelifi", "Lounis"]
CITIES = ["Algiers", "Oran", "Constantine", "Blida", "Tlemcen", "Setif", "Annaba"]
BANKS = ["Banque du Littoral", "Atlas Credit Bank", "Numidia Bank", "Sahel Banking Group", "Casbah Finance Bank",
         "Tassili Retail Bank", "Banque Mediterraneenne d'Investissement"]
OTHERS = ["Oasis Telecom", "Saharan Retail Group", "Petrolia Energy Services", "Atlas Pharma Distribution",
          "Kenza Retail", "Hoggar Logistics", "Medina Food Industries"]
SCHOOLS = ["USTHB Algiers", "University of Oran 1", "ESI Algiers", "University of Constantine 2", "ENSSEA Kolea"]

A_EXP = ["Built {n} Power BI dashboards for the retail banking credit-risk team, used weekly by {m} branch managers.",
         "Designed the Power BI loan portfolio report (DAX, Power Query) monitoring non-performing loans across {k} branches.",
         "Automated the monthly banking KPI reporting with SQL Server and Power BI, cutting preparation time from 3 days to 4 hours.",
         "Delivered a Power BI deposits and liquidity dashboard for the bank's treasury department."]
SQL_EXP = ["Wrote complex SQL queries (window functions, CTEs) on a {g} GB data warehouse.",
           "Modelled a star schema in SQL Server for customer and transaction data.",
           "Maintained daily SQL extraction jobs feeding management reports."]
B_EXP = ["Developed Power BI sales dashboards covering {k} retail stores for the commercial director.",
         "Built a Power BI network-quality report for the telecom operations team (DAX, row-level security).",
         "Created Power BI supply-chain dashboards tracking stock-outs across {k} warehouses.",
         "Replaced 40 Excel reports with a single Power BI model for the finance controlling team."]
C_EXP = ["Produced credit-risk reports in Excel VBA and SAS for the bank's risk committee.",
         "Built Tableau dashboards on loan applications for the retail banking network.",
         "Analysed card transaction data in SQL to detect fraud patterns for the bank.",
         "Prepared Basel regulatory reporting datasets with SQL and Excel for the banking supervisor."]
NEUTRAL_EXP = ["Presented monthly analyses to senior management.", "Trained {k} colleagues on data quality rules.",
               "Documented data definitions in the team wiki."]
E_PROFILES = [
    ("Digital Marketing Specialist", ["Managed social media campaigns with a monthly budget of 2 M DZD.",
                                      "Grew Instagram audience by 60% in one year.", "Wrote newsletters and press releases."],
     "Social media, Canva, Google Ads, copywriting"),
    ("Accountant", ["Prepared monthly closing and VAT declarations.", "Reconciled supplier accounts in Sage.",
                    "Supported the annual external audit."], "Sage, Excel, IFRS basics"),
    ("HR Assistant", ["Organised onboarding for 35 new hires.", "Maintained personnel files and payroll inputs.",
                      "Coordinated training sessions."], "HRIS, Excel, labour law basics"),
    ("Web Developer", ["Developed a React front end for an e-commerce website.", "Built REST APIs in Node.js.",
                       "Set up CI pipelines with GitHub Actions."], "JavaScript, React, Node.js, MySQL"),
    ("Logistics Coordinator", ["Planned daily deliveries for 25 trucks.", "Negotiated rates with transport subcontractors.",
                               "Reduced late deliveries by 18%."], "Excel, ERP, route planning"),
    ("Customer Service Agent", ["Handled 60 customer calls per day.", "Resolved complaints within SLA.",
                                "Trained new agents on scripts."], "Communication, CRM basics"),
]
COURSE_PBI = ["Power BI - 2-day introductory training course, DataSkills Academy ({y})",
              "Introduction to Power BI - two-day workshop, Algiers Business School ({y})"]
COURSE_BANK = ["Banking fundamentals - two-day training course, Institut de Formation Bancaire ({y})"]


def _years(rng):
    start = rng.randint(2014, 2020)
    return start, rng.randint(start + 2, 2025)


def make_resume(rng: random.Random, kind: str, name: str, email: str) -> str:
    city = rng.choice(CITIES)
    s, e = _years(rng)
    fmt = dict(n=rng.randint(8, 25), m=rng.randint(20, 80), k=rng.randint(12, 140), g=rng.randint(50, 900), y=rng.randint(2022, 2025))
    edu = f"- Master in {rng.choice(['Statistics', 'Applied Mathematics', 'Computer Science', 'Finance', 'Economics'])}, {rng.choice(SCHOOLS)} ({s - 1})"
    training, skills = [], ["SQL", "Excel"]
    if kind == "A":
        title, comp = "Data Analyst", rng.choice(BANKS)
        bullets = rng.sample(A_EXP, 2) + rng.sample(SQL_EXP, 1)
        summary = f"Data analyst with {e - s} years in the banking sector, specialised in reporting and BI."
        skills += ["Power BI", "DAX", "Python"] if rng.random() < 0.6 else ["Power BI", "DAX"]
        second = (f"Junior Analyst - {rng.choice(OTHERS)} ({s - 2}-{s})", [rng.choice(NEUTRAL_EXP)])
    elif kind == "B":
        title, comp = "BI Analyst", rng.choice(OTHERS)
        bullets = rng.sample(B_EXP, 2) + rng.sample(SQL_EXP, 1)
        summary = f"BI analyst with {e - s} years building dashboards for operations and sales teams."
        skills += ["Power BI", "DAX"]
        second = (f"Reporting Assistant - {rng.choice(OTHERS)} ({s - 2}-{s})", [rng.choice(NEUTRAL_EXP)])
    elif kind == "C":
        title, comp = "Risk Data Analyst", rng.choice(BANKS)
        bullets = rng.sample(C_EXP, 3)
        summary = f"Analyst with {e - s} years of banking experience in credit risk and regulatory reporting."
        skills += ["SAS", "Tableau", "VBA"]
        second = (f"Intern - {rng.choice(BANKS)} ({s - 1}-{s})", ["Supported the credit department with data entry and controls."])
    elif kind == "D1":  # the trap: banking experience, Power BI only through a 2-day course
        title, comp = "Banking Data Analyst", rng.choice(BANKS)
        bullets = rng.sample(C_EXP, 2) + rng.sample(SQL_EXP, 1)
        summary = f"Analyst with {e - s} years in a bank, eager to grow in business intelligence."
        training.append(rng.choice(COURSE_PBI).format(**fmt))
        skills += ["Power BI (basics)", "VBA"]
        second = (f"Teller - {rng.choice(BANKS)} ({s - 2}-{s})", ["Served retail customers and processed transactions."])
    elif kind == "D2":  # Power BI experience, banking only through a course
        title, comp = "BI Analyst", rng.choice(OTHERS)
        bullets = rng.sample(B_EXP, 2) + rng.sample(SQL_EXP, 1)
        summary = f"BI analyst with {e - s} years, interested in moving to the banking sector."
        training.append(COURSE_BANK[0].format(**fmt))
        skills += ["Power BI", "DAX"]
        second = (f"Assistant - {rng.choice(OTHERS)} ({s - 2}-{s})", [rng.choice(NEUTRAL_EXP)])
    else:  # E: unrelated profile
        title, lines, sk = rng.choice(E_PROFILES)
        comp, bullets, summary = rng.choice(OTHERS), lines, f"{title} with {e - s} years of experience."
        skills = [x.strip() for x in sk.split(",")]
        second = (f"Assistant - {rng.choice(OTHERS)} ({s - 2}-{s})", ["Supported daily team operations."])
    exp = [f"{title} - {comp} ({s}-{e})"] + [f"- {b.format(**fmt)}" for b in bullets]
    exp += [second[0]] + [f"- {b.format(**fmt)}" for b in second[1]]
    if not training:
        training.append(rng.choice(["Agile project management - online class (2023)", "Business English - B2 certificate (2022)",
                                    "Data visualisation principles - webinar (2024)"]))
    return "\n".join([name, f"{title} | {city}, Algeria | {email}", "", "SUMMARY", summary, "", "EXPERIENCE", *exp, "",
                      "EDUCATION", edu, "", "TRAINING & CERTIFICATIONS", *[f"- {t}" for t in training], "",
                      "SKILLS", ", ".join(skills), "", "LANGUAGES", "Arabic, French, English"])


def make_pdf(text: str) -> bytes:
    """Tiny valid PDF (Helvetica, one text line per resume line)."""
    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    lines = text.splitlines()
    pages = [lines[i:i + 55] for i in range(0, len(lines), 55)] or [[]]
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", None, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    kids = []
    for pl in pages:
        stream = ("BT /F1 10 Tf 13 TL 50 810 Td " + " ".join(f"({esc(ln)}) '" for ln in pl) + " ET").encode("latin-1", "replace")
        objs.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        content_no = len(objs)
        objs.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>" % content_no)
        kids.append(len(objs))
    objs[1] = b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % k for k in kids) + b"] /Count %d >>" % len(kids)
    out, offsets = BytesIO(), []
    out.write(b"%PDF-1.4\n")
    for i, o in enumerate(objs, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % i + o + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1))
    for off in offsets:
        out.write(b"%010d 00000 n \n" % off)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref))
    return out.getvalue()


def extract_text(pdf_bytes: bytes) -> str:
    reader = PdfReader(BytesIO(pdf_bytes))
    return "\n".join((p.extract_text() or "") for p in reader.pages).strip()

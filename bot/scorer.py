"""Keyword match score.

One skill per line; alternatives separated by "|" (JavaScript|JS).
Required skills are worth 80% and nice-to-have 20%.
If a job has no nice-to-have skills, required skills are worth 100%.
"""
import re


def parse_skills(text):
    skills = []
    for line in (text or "").splitlines():
        names = [n.strip() for n in line.split("|") if n.strip()]
        if names:
            skills.append(names)
    return skills


def has_term(text, term):
    # Whole-term match, so "Java" does not match "JavaScript" and "C++" works.
    words = r"\s+".join(re.escape(w) for w in term.split())
    pattern = rf"(?<![A-Za-z0-9+#]){words}(?![A-Za-z0-9+#])"
    return re.search(pattern, text, re.IGNORECASE) is not None


def _split(text, skills):
    hit, miss = [], []
    for names in skills:
        (hit if any(has_term(text, n) for n in names) else miss).append(names[0])
    return hit, miss


def score_resume(text, required, nice=""):
    req, extra = parse_skills(required), parse_skills(nice)
    req_hit, req_miss = _split(text, req)
    nice_hit, nice_miss = _split(text, extra)
    req_ratio = len(req_hit) / len(req) if req else 0
    if extra:
        score = 80 * req_ratio + 20 * len(nice_hit) / len(extra)
    else:
        score = 100 * req_ratio
    return {
        "score": round(score, 1),
        "matched": req_hit + nice_hit,
        "missing": req_miss + nice_miss,
    }


SECTIONS = ("education", "experience", "project", "skill")


def resume_quality(text):
    """Up to 10 points: contact details and the usual resume sections."""
    points = 0
    if re.search(r"[\w.+-]+@[\w-]+\.\w+", text):
        points += 1
    if re.search(r"\d[\d ()-]{8,}\d", text):
        points += 1
    return points + 2 * sum(bool(re.search(rf"\b{s}", text, re.IGNORECASE)) for s in SECTIONS)


def ats_score(text, required, nice="", min_years=0, years=None):
    """ATS score out of 100: required 60, nice-to-have 15, experience 15, resume quality 10.

    A job without nice-to-have skills gives all 75 skill points to required ones.
    Unstated experience gets provisional credit; the pipeline then asks a human.
    """
    req, extra = parse_skills(required), parse_skills(nice)
    req_hit, req_miss = _split(text, req)
    nice_hit, nice_miss = _split(text, extra)
    req_max = 60 if extra else 75
    parts = [("Required skills", req_max * len(req_hit) / len(req) if req else 0, req_max)]
    if extra:
        parts.append(("Nice-to-have skills", 15 * len(nice_hit) / len(extra), 15))
    exp = 15 if not min_years or years is None else 15 * min(years / min_years, 1)
    parts.append(("Experience", exp, 15))
    parts.append(("Resume quality", resume_quality(text), 10))
    return {
        "score": round(sum(p[1] for p in parts), 1),
        "matched": req_hit + nice_hit,
        "missing": req_miss + nice_miss,
        "breakdown": [(label, round(got, 1), top) for label, got, top in parts],
    }

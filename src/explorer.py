"""Read-only projections over one frozen research run. No job search dependency."""

from collections import Counter
from itertools import combinations
from statistics import quantiles
from pathlib import Path
import json
import re

from .analysis.pay import annual_pay
from .analysis.skills import ALIAS_MAP, canonicalise, mentioned


def workplace(text):
    if re.search(r"\bhybrid\b", text, re.I):
        return "Hybrid"
    if re.search(r"\b(on[ -]?site|in[ -]office|no remote|not remote)\b", text, re.I):
        return "On-site"
    if re.search(r"\b(remote|work from home|fully distributed)\b", text, re.I):
        return "Remote"
    return "Unknown"


def dataset(run, root=Path("outputs")):
    evidence = json.loads((root / run["id"] / "evidence.json").read_text())
    facts = {i["id"]: i for i in evidence["analysis"] if i["relevant"]}
    rows = []
    for p in evidence["postings"]:
        if p["id"] not in facts:
            continue
        item = facts[p["id"]]
        row = {
            k: p.get(k) or ""
            for k in (
                "id",
                "title",
                "company",
                "location",
                "url",
                "description",
                "created",
            )
        }
        row["url"] = row["url"].split("?")[0]
        row["skills"] = sorted(set(map(canonicalise, item["skills"])) - {""})
        row["level"] = item.get("seniority", "unknown").lower()
        row["mode"] = workplace(row["title"] + " " + row["description"])
        row["pay"] = annual_pay(p, evidence["stats"]["currency"])
        rows.append(row)
    stats = evidence["stats"]
    if not rows or len(rows) != stats["n"] or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Inconsistent posting IDs")
    values = [r["pay"] for r in rows if r["pay"]]
    if len(values) >= 4:
        lo, _, hi = quantiles(values, n=4, method="inclusive")
        margin = 1.5 * (hi - lo)
        for r in rows:
            if r["pay"] and not lo - margin <= r["pay"] <= hi + margin:
                r["pay"] = None
    if sum(bool(r["pay"]) for r in rows) != stats["pay"]["n"]:
        raise ValueError("Pay sample mismatch")
    counts = Counter(s for r in rows for s in r["skills"])
    pairs = Counter(pair for r in rows for pair in combinations(r["skills"], 2))
    links = [
        dict(a=a, b=b, count=n, jaccard=n / (counts[a] + counts[b] - n))
        for (a, b), n in pairs.most_common()
    ]
    plan = run.get("approved") or {}
    return dict(
        id=run["id"],
        title=(plan.get("title_variants") or [run["request"]["role"]])[0],
        location=plan.get("location") or run["request"]["location"],
        created=run["created"],
        rows=rows,
        skills=dict(counts.most_common()),
        links=links,
        currency=stats["currency"],
        pay=stats["pay"],
    )


def terms(text, skills):
    return {canonicalise(s) for s in set(ALIAS_MAP).union(skills) if mentioned(s, text)}


def review(text, data):
    """Suggest edits without inventing role requirements, salary or benefits."""
    skills = data["skills"]
    found = sorted(terms(text, skills))
    n = len(data["rows"])
    findings = []
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    title = lines[0] if len(lines[0]) <= 90 else ""
    has_title = mentioned(data["title"], title)
    has_pay = bool(
        re.search(
            r"(?:[$£€₹]|\b(?:INR|USD|GBP|EUR|CAD|AUD|salary|pay|compensation)\b)\s*[:=–-]?\s*[$£€₹]?\s*\d|\b\d+(?:\.\d+)?\s*(?:lpa|lakhs?|usd|inr|gbp|eur|cad|aud)\b",
            text,
            re.I,
        )
    )
    if not has_title:
        findings.append(
            "Check the headline against the research title. Keep the original if the scope differs."
        )
    if not has_pay:
        findings.append(
            "No explicit salary amount detected. Confirm a budget before adding a pay range."
        )
    mode = workplace(text)
    if mode == "Unknown":
        findings.append("Specify the office, hybrid schedule or remote eligibility.")
    if not re.search(
        r"\b(responsibilities|duties|you will|you.ll|deliverables|what you.do)\b",
        text,
        re.I,
    ):
        findings.append("Describe concrete outcomes for the first months in the role.")
    if len(found) >= 5 and not re.search(
        r"preferred|nice.to.have|optional|desirable", text, re.I
    ):
        findings.append(
            "Separate essential skills from preferences. The draft preserves all existing requirements."
        )
    matches = [
        r["id"] for r in data["rows"] if found and set(found) <= set(r["skills"])
    ]
    if found and len(matches) < 3:
        findings.append(
            f"Only {len(matches)} of {n} excerpts mention all detected skills together. Check which ones are essential."
        )
    revised = text.strip()
    edits = []
    for pattern, replacement in [
        (r"young and energetic", "motivated"),
        (r"young professional", "professional"),
        (r"native English speaker", "proficient English speaker"),
        (r"rockstar|ninja|guru", "specialist"),
        (r"recent graduates only", "applicants with relevant training"),
    ]:

        def replace(m):
            edits.append(f"“{m.group()}” → “{replacement}”")
            return replacement

        revised = re.sub(r"\b(?:" + pattern + r")\b", replace, revised, flags=re.I)
    if not has_title:
        revised = data["title"] + "\n\n" + revised
    extras = []
    if not has_pay:
        extras.append("Annual pay · [confirm range in " + data["currency"] + "]")
    if mode == "Unknown":
        extras.append("Work arrangement · [confirm location and schedule]")
    if extras:
        revised += "\n\n" + "\n".join(extras)
    missing = [k for k in skills if k not in found][:5]
    return dict(
        found=found,
        missing=missing,
        findings=findings,
        edits=edits,
        revised=revised,
        matches=matches,
        words=len(text.split()),
        pay=has_pay,
        mode=mode,
    )

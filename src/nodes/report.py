import json
import re
from pathlib import Path

from .. import prompts, progress
from ..llm import structured
from ..schemas import (
    Brief,
    BriefPlan,
    NoEvidence,
    HiringOutlook,
    Insight,
    Recommendations,
    RunNotes,
)
from ..state import State


def template(s: State) -> Brief | NoEvidence:
    a = s["stats"]
    n, p, c = a["n"], a["pay"], a["currency"]
    title = next(iter(a["titles"]), s["target"]["role"])
    band = (
        f"{c} {p['p25']:,.0f}–{p['p75']:,.0f} per year"
        if p["n"] >= 3
        else "Insufficient pay data"
    )

    def leaders(key):
        return ", ".join(f"{k} ({v})" for k, v in a[key].items()) or "insufficient data"

    statements = dict(
        Demand=f"{n} relevant posting{'s' if n != 1 else ''}, {a['recent']} dated within the past week."
        if n
        else "Insufficient data to assess demand.",
        Pay=f"Annual median {c} {p['median']:,.0f}. Disclosure share {p['disclosure_share']:.0%}."
        if p["n"]
        else "Pay data unavailable.",
        Skills="Skill mentions by posting: " + leaders("skills"),
        Employers=f"{a['employers']} distinct employers. Leading counts: "
        + leaders("companies"),
    )

    def label(value):
        return re.sub(r"[.!?]+(?=\s|$)", "", " ".join(value.split()))

    target = s["target"]
    market = f"{label(target['role'])} around {label(target['location'])}"
    summary = f"For {market}, {n} of {a['analysed']} analysed ad{'s' if a['analysed'] != 1 else ''} matched the role"
    if a.get("title_rescues"):
        summary += f", including {a['title_rescues']} based on title after model disagreement"
    if a["analysed"] < a["target"]:
        summary += f" (below the {a['target']}-ad target)"
    summary += "."
    if n:
        leading, count = next(iter(a["locations"].items()), ("", 0))
        if count:
            summary += f" The most common location was {label(leading)} ({count} ad{'s' if count != 1 else ''})."
        if p["n"]:
            caveat = " and are directional" if p["n"] < 10 else ""
            summary += f" Pay figures use {p['n']} usable disclosure{'s' if p['n'] != 1 else ''}{caveat}."
        else:
            summary += " No usable pay disclosures were available."
    else:
        summary += " There is insufficient evidence for a hiring outlook."
    insights = [
        Insight(
            topic=k,
            statement=("Directional: " if a["confidence"][k] == "Low" else "") + v,
            confidence=a["confidence"][k],
            postings_count=a["counts"][k],
        )
        for k, v in statements.items()
    ]
    model = Brief if n else NoEvidence
    return model(
        summary=summary,
        insights=insights,
        recommendations=Recommendations(
            title=title, salary_band=band, skills=list(a["skills"])
        ),
        outlook=HiringOutlook(
            rating=a["rating"],
            confidence=a["signals"]["confidence"],
            reason=a["signals"]["reason"],
        )
        if n
        else None,
        run_notes=RunNotes(
            clarifications=s.get("clarifications", []),
            postings_analysed=a["analysed"],
            notes=s["run_notes"],
        ),
    )


def validate_numbers(b, stats):
    """Validate values by field and topic, never by membership in a pool of numbers."""
    expected = template(dict(stats=stats, target=stats["market"], run_notes=[]))
    for key in ("summary", "recommendations", "outlook"):
        if getattr(b, key) != getattr(expected, key):
            raise ValueError(f"Unverified {key}")
    if b.run_notes.postings_analysed != stats["analysed"]:
        raise ValueError("Invalid counts")
    if len(b.insights) != len(expected.insights) or {
        i.topic: i for i in b.insights
    } != {i.topic: i for i in expected.insights}:
        raise ValueError("Insight does not match the evidence")


def write_brief(s: State) -> dict:
    """Use the model for prioritisation. Bind all claims to computed facts."""
    progress.update(operation="Writing and checking the report")
    a = s["stats"]
    b = template(s)
    notes = []
    if a["n"]:

        def check(plan):
            if not a["counts"][plan.lead]:
                raise ValueError("Choose a topic with evidence")

        plan = structured(
            BriefPlan,
            prompts.BRIEF.format(stats_json=json.dumps(a)),
            notes,
            check,
            fallback=False,
        )
        if plan:
            b.insights.sort(key=lambda i: i.topic != plan.lead)
        else:
            notes.append("Used deterministic insight order after validation failure.")
    if a.get("title_rescues"):
        notes.append(f"Included by title despite model rejection: {a['title_rescues']} of {a['n']} matches. The excerpts may not establish duties. See individual decisions in evidence.json.")
    if not s.get("coverage_ok"):
        notes.append(
            f"Limited coverage: {a['n']} relevant ads after {a['attempts']} attempt{'s' if a['attempts'] != 1 else ''}. Minimum requested: {a['minimum']}."
        )
    if a["n"] and not a["signals"]["sufficient"]:
        notes.append(
            "Competitive is a low-confidence planning assumption because the evidence is sparse."
        )
    notes.append(
        "Pay is annual in "
        + a["currency"]
        + ". Explicit hourly and monthly pay use 2080 and 12. Missing units on Adzuna ranges are treated as annual. Incompatible currencies and unknown units are excluded."
    )
    notes.append(
        "Analysis methods: "
        + json.dumps(a["methods"])
        + ". Location counts: "
        + json.dumps(a["locations"])
    )
    validate_numbers(b, a)
    b.run_notes.notes.extend(notes)
    return dict(brief=b, run_notes=notes)


def markdown(b):
    r, o = b.recommendations, b.outlook
    lines = ["# Talent Market Scout", "## Summary", b.summary, "## Insights"]
    lines.extend(
        f"- **{i.topic}** ({i.confidence}, n={i.postings_count}) — {i.statement}"
        for i in b.insights
    )
    lines += [
        "## Recommendations",
        f"- Title: {r.title}",
        f"- Pay: {r.salary_band}",
        f"- Skills: {', '.join(r.skills) or 'Unavailable'}",
        "## Outlook",
        f"**{o.rating}** ({o.confidence}) — {o.reason}"
        if o
        else "Insufficient evidence. No rating issued.",
        "## Run notes",
        f"Analysed: {b.run_notes.postings_analysed}",
    ]
    lines.extend(f"- {x['q']} — {x['a']}" for x in b.run_notes.clarifications)
    lines.extend("- " + note for note in b.run_notes.notes)
    return "\n\n".join(lines) + "\n"


def render_outputs(s: State) -> dict:
    """Persist the validated brief and evidence for this run."""
    path = Path("outputs") / s["run_id"]
    try:
        path.mkdir(parents=True, exist_ok=True)
        (path / "brief.md").write_text(markdown(s["brief"]))
        (path / "brief.json").write_text(s["brief"].model_dump_json(indent=2))
        (path / "evidence.json").write_text(
            json.dumps(
                dict(
                    stats=s["stats"],
                    postings=s.get("postings", []),
                    analysis=s.get("batch_results", []),
                ),
                indent=2,
            )
        )
    except OSError as exc:
        return dict(errors=[str(exc)], run_notes=[str(exc)])
    return {}

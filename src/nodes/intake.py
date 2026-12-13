import json
import re
from .. import prompts
from ..llm import structured
from ..schemas import ClarityCheck
from ..state import State

VAGUE = {
    "",
    "idk",
    "i don't know",
    "unknown",
    "not sure",
    "anything",
    "any",
    "whatever",
    "unsure",
    "no idea",
    "n/a",
}
ROLE_WORDS = (
    "role",
    "discipline",
    "profession",
    "title",
    "specialty",
    "specialisation",
    "specialization",
    "type of",
)
REGIONS = {
    "texas",
    "california",
    "new york state",
    "florida",
    "washington",
    "karnataka",
    "maharashtra",
    "springfield",
    "cambridge",
    "abc",
}
MARKETS = {
    "in": (
        "india",
        "in",
        "bangalore",
        "bengaluru",
        "mumbai",
        "pune",
        "delhi",
        "hyderabad",
        "chennai",
        "karnataka",
        "maharashtra",
    ),
    "us": (
        "us",
        "usa",
        "united states",
        "united states of america",
        "texas",
        "tx",
        "austin",
        "tulsa",
        "california",
        "ca usa",
        "new york",
        "seattle",
        "chicago",
        "san francisco",
    ),
    "gb": ("uk", "gb", "united kingdom", "england", "scotland", "london", "manchester"),
    "ca": ("canada", "toronto", "vancouver", "montreal"),
    "au": ("au", "australia", "sydney", "melbourne"),
    "de": ("de", "germany", "berlin", "munich"),
    "fr": ("fr", "france", "paris", "lyon"),
}


def market(place):
    parts = [x.strip().casefold().replace(".", "") for x in place.split(",")]
    # Explicit final component takes precedence over ambiguous city names.
    if len(parts) > 1 and parts[-1] == "ca":
        return (
            "us"
            if parts[0] in {"san francisco", "los angeles", "san diego", "san jose"}
            else None
        )
    return next((k for k, names in MARKETS.items() if parts[-1] in names), None)


def context(s):
    return dict(
        request=s["request"].model_dump(),
        default_country=s.get("default_country", ""),
        clarifications=s.get("clarifications", []),
    )


def slot(question):
    return "role" if any(t in question.lower() for t in ROLE_WORDS) else "location"


def latest(s):
    return {slot(p["q"]): p for p in s.get("clarifications", [])}


def vague(value):
    return value.strip(" .?!").casefold() in VAGUE


def local_target(s):
    values = s["request"].model_dump()
    for field, pair in latest(s).items():
        if not vague(pair["a"]):
            values[field] = pair["a"]
    return values["role"], values["location"]


def intake(s: State) -> dict:
    """Ask for unresolved fields only, with at most two clarification rounds."""
    role, place = local_target(s)
    notes = []
    generic = re.sub(
        r"^(?:(?:senior|junior|lead|staff|principal|sr\.?|jr\.?)\s+)+",
        "",
        role.casefold(),
    ).strip()
    examples = {
        "engineer": "software, civil or mechanical",
        "manager": "product, sales or operations",
        "developer": "frontend, mobile or backend",
        "analyst": "data, business or financial",
    }
    gaps = {}
    if generic in examples or generic == "xyz" or vague(role):
        gaps["role"] = (
            f"Which specific role or discipline ({examples.get(generic, 'for example, data analysis')})?"
        )
    if place.casefold() in REGIONS or vague(place):
        gaps["location"] = (
            "Which city and country should I search, or should I cover the whole region?"
        )
    # Only consult Ollama when its answer can change a question below.
    check = None
    if not gaps and (len(role.split()) == 1 or not market(place)):
        check = structured(
            ClarityCheck,
            prompts.INTAKE.format(
                role=role,
                location=place,
                details=s["request"].model_dump(exclude={"role", "location"}),
                clarifications=json.dumps(context(s)["clarifications"]),
            ),
            notes,
        )
    if check and not gaps:
        for q in check.questions:
            if any(
                t in q.lower()
                for t in ("industry", "company", "salary", "seniority", "work mode")
            ):
                continue
            if slot(q) == "role" and len(role.split()) == 1:
                gaps["role"] = q
            elif (
                slot(q) == "location"
                and not market(place)
                and any(
                    t in q.lower()
                    for t in ("city", "location", "country", "region", "where", "state")
                )
            ):
                gaps["location"] = q
    for field, pair in latest(s).items():
        if vague(pair["a"]):
            gaps[field] = pair["q"]
    if s.get("rounds", 0) >= 2 and gaps:
        notes.append(
            "Assumed original scope for unresolved fields: "
            + ", ".join(gaps)
            + f". Effective request: {role} in {place}."
        )
        gaps.clear()
    return dict(clarifying_questions=list(gaps.values()), run_notes=notes)

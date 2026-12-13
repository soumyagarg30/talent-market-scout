from langgraph.types import interrupt

from ..config import CURRENCY
from ..schemas import SearchPlan
from ..state import State


def clarify(s: State) -> dict:
    """Pause on questions, append answers and increment rounds."""
    # Resume replays this function from the top, so side effects must follow interrupt.
    answers = interrupt({"questions": s["clarifying_questions"]})
    pairs = [
        dict(q=q, a=answers[i].strip() if i < len(answers) else "")
        for i, q in enumerate(s["clarifying_questions"])
    ]
    return dict(
        clarifications=s.get("clarifications", []) + pairs,
        clarifying_questions=[],
        rounds=s.get("rounds", 0) + 1,
        run_notes=["Clarification round completed."],
    )


def approve_plan(s: State) -> dict:
    """Pause for approval and replace the search plan and target when edited."""
    data = interrupt({"plan": s["search_plan"].model_dump()})
    plan = s["search_plan"] if data == "approve" else SearchPlan.model_validate(data)
    if plan.country_code not in CURRENCY:
        raise ValueError("Unsupported market")
    return dict(
        search_plan=plan,
        confirm_market=False,
        target=dict(role=plan.title_variants[0], location=plan.location),
        run_notes=["Plan approved: " + plan.model_dump_json()],
    )

import operator
from typing import Annotated, TypedDict
from .schemas import HiringRequest, SearchPlan, Brief, NoEvidence

Append = Annotated[list, operator.add]


class State(TypedDict, total=False):
    """Each invocation starts on a fresh thread."""

    # Client -> all nodes
    request: HiringRequest
    run_id: str
    # Browser -> planner, scoped to the saved location
    default_country: str
    # Intake -> pause
    clarifying_questions: list[str]
    # Pause -> intake and planner
    clarifications: list[dict]
    rounds: int
    # Planner -> analysis and report
    target: dict
    # Planner and broadener -> fetch
    search_plan: SearchPlan
    # Fetch -> coverage and batches
    postings: Append
    # Fetch -> subsequent fetches
    seen_ids: list[str]
    # Broadener -> coverage
    retry_count: int
    confirm_market: bool
    halt_search: bool
    # Cumulative analysis -> router
    coverage_ok: bool
    # Workers -> merge
    batch_results: Append
    # Merge -> writer
    stats: dict
    # Writer -> renderer
    brief: Brief | NoEvidence
    # All stages -> report and clients
    run_notes: Append
    errors: Append

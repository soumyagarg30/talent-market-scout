import os
from uuid import uuid4

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from .config import APPROVE, CAP
from .tools.budget import remaining
from .nodes.analysis import analyse_batch, dispatch_batches, merge_analysis
from .nodes.clarify import approve_plan, clarify
from .nodes.intake import intake
from .nodes.report import render_outputs, write_brief
from .nodes.search import broaden_search, fetch_postings, plan_search
from .state import State


def route_clarity(s):
    return "clarify" if s["clarifying_questions"] else "plan_search"


def route_coverage(s):
    """Decide only after classifying every new unique posting."""
    if (
        not s["coverage_ok"]
        and s["retry_count"] < 2
        and remaining()
        and len(s.get("postings", [])) < CAP
        and not s.get("halt_search")
    ):
        return "broaden_search"
    return "write_brief"


def build(approval=APPROVE, checkpoint_path=None):
    g = StateGraph(State)
    for node in (
        intake,
        clarify,
        plan_search,
        fetch_postings,
        broaden_search,
        analyse_batch,
        merge_analysis,
        write_brief,
        render_outputs,
    ):
        g.add_node(node)
    g.add_edge(START, "intake")
    g.add_conditional_edges("intake", route_clarity, ["clarify", "plan_search"])
    g.add_edge("clarify", "intake")
    g.add_node(approve_plan)
    g.add_conditional_edges(
        "plan_search",
        lambda s: (
            "approve_plan" if approval or s.get("confirm_market") else "fetch_postings"
        ),
        ["approve_plan", "fetch_postings"],
    )
    g.add_edge("approve_plan", "fetch_postings")
    g.add_edge("fetch_postings", "dispatch")
    g.add_edge("broaden_search", "fetch_postings")
    g.add_node("dispatch", lambda s: {})
    g.add_conditional_edges(
        "dispatch", dispatch_batches, ["analyse_batch", "merge_analysis"]
    )
    g.add_edge("analyse_batch", "merge_analysis")
    g.add_conditional_edges(
        "merge_analysis", route_coverage, ["broaden_search", "write_brief"]
    )
    g.add_edge("write_brief", "render_outputs")
    g.add_edge("render_outputs", END)
    serde = JsonPlusSerializer(
        allowed_msgpack_modules=[
            ("src.schemas", name)
            for name in ("HiringRequest", "SearchPlan", "Brief", "NoEvidence")
        ]
    )
    if checkpoint_path is not None:
        import sqlite3
        from langgraph.checkpoint.sqlite import SqliteSaver
        from langgraph.store.sqlite import SqliteStore
        from . import storage

        conn = sqlite3.connect(checkpoint_path, check_same_thread=False, timeout=10)
        store = SqliteStore(
            sqlite3.connect(
                storage.DB, check_same_thread=False, timeout=10, isolation_level=None
            )
        )
        store.setup()
        return g.compile(checkpointer=SqliteSaver(conn, serde=serde), store=store)
    return g.compile(checkpointer=MemorySaver(serde=serde))


def missing():
    return [k for k in ("ADZUNA_APP_ID", "ADZUNA_APP_KEY") if not os.getenv(k)]


def start(request):
    uid = uuid4().hex
    return dict(request=request, run_id=uid), dict(
        configurable=dict(thread_id=uid),
        max_concurrency=max(1, min(8, int(os.getenv("SCOUT_WORKERS", "1")))),
        recursion_limit=40,
    )

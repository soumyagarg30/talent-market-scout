"""Recheck saved sample facts without calling any external service."""

import json
from pathlib import Path
from src.storage import history
from src.schemas import HiringRequest, SearchPlan
from src.nodes.analysis import verify_item, merge_analysis
from src.nodes.report import render_outputs, template
from .run_samples import export
from .collect import markets


def review(uid, r):
    evidence = json.loads((Path("outputs") / uid / "evidence.json").read_text())
    role, place, country = markets[int(r["request"]["location"] == "Texas")]
    plan = SearchPlan(
        title_variants=[role, "Senior " + role],
        location=place,
        country_code=country,
        target_n=50,
        single_page=True,
    )
    rows = evidence["postings"]
    lookup = {p["id"]: p for p in rows}
    for row in rows:
        row["url"] = (row.get("url") or "").split("?")[0]
    items = [verify_item(i, lookup[i["id"]], role) for i in evidence["analysis"]]
    notes = [n for n in r["notes"] if not n.startswith("Review:")]
    notes.append(
        "Review: used measured counts for the summary, checked explicit title matches and filtered unsupported skill terms. One-page outlook confidence is capped at Medium."
    )
    state = dict(
        run_id=uid,
        postings=rows,
        batch_results=items,
        search_plan=plan,
        target=dict(role=role, location=place),
        run_notes=notes,
        clarifications=r["brief"]["run_notes"]["clarifications"],
    )
    state.update(merge_analysis(state))
    state["brief"] = template(state)
    assert not render_outputs(state)
    export(
        state,
        uid,
        HiringRequest.model_validate(r["request"]),
        r["created"],
        r["steps"],
        role,
        place,
        country,
    )


if __name__ == "__main__":
    for uid, run in history().items():
        if run.get("sample"):
            review(uid, run)

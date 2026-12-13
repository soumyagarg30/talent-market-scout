"""Use locally collected real pages only. Run scripts.collect first if necessary."""

import os
from pathlib import Path
from datetime import datetime
from shutil import copyfile
from langgraph.types import Command
from src.graph import build, start
from src.schemas import HiringRequest, SearchPlan
from src.storage import put
from .collect import markets


def sample(role, place, country):
    request = HiringRequest(
        role="Engineer" if country == "us" else role,
        location="Texas" if country == "us" else place,
    )
    data, cfg = start(request)
    uid = data["run_id"]
    created = datetime.now().isoformat()
    graph = build(True)
    steps = []
    while True:
        for update in graph.stream(data, cfg, stream_mode="updates"):
            for node in update:
                print(place, node, flush=True)
                if node != "__interrupt__":
                    steps.append(node)
        snapshot = graph.get_state(cfg)
        if not snapshot.interrupts:
            break
        pause = snapshot.interrupts[0].value
        if "questions" in pause:
            data = Command(
                resume=[
                    place
                    if any(x in q.lower() for x in ("location", "city", "country"))
                    else role
                    for q in pause["questions"]
                ]
            )
        else:
            plan = SearchPlan(
                title_variants=[role, "Senior " + role],
                location=place,
                country_code=country,
                target_n=50,
                single_page=True,
            )
            data = Command(resume=plan.model_dump())
    s = snapshot.values
    if not s["stats"]["n"]:
        raise RuntimeError("No verified jobs. Check page cache.")
    export(s, uid, request, created, steps, role, place, country)


def export(s, uid, request, created, steps, role, place, country):
    folder = Path("samples") / ("bangalore" if country == "in" else "austin")
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("brief.md", "brief.json"):
        copyfile(Path("outputs") / uid / name, folder / name)
    (folder / "questions.md").write_text(
        "\n".join(f"- {p['q']} — {p['a']}" for p in s.get("clarifications", []))
        or "No clarification needed."
    )
    ids = {i["id"] for i in s["batch_results"] if i["relevant"]}
    sources = [
        {k: r.get(k) for k in ("title", "company", "location", "url")}
        for r in s["postings"]
        if r["id"] in ids
    ]
    for source in sources:
        source["url"] = (source.get("url") or "").split("?")[0]
    (folder / "sources.md").write_text(
        "# Relevant Adzuna listings\n\n"
        + "\n".join(
            f"- [{r['title']}]({r['url']}) — {r['company']}, {r['location']}"
            for r in sources
        )
    )
    put(
        "run",
        uid,
        dict(
            id=uid,
            created=created,
            request=request.model_dump(),
            phase="done",
            steps=steps,
            notes=s["run_notes"],
            brief=s["brief"].model_dump(),
            stats=s["stats"],
            sources=sources,
            found=len(s["postings"]),
            processed=len(s["batch_results"]),
            sample=True,
            approved=s["search_plan"].model_dump(),
        ),
    )
    print(uid, s["stats"], flush=True)


if __name__ == "__main__":
    os.environ["ADZUNA_APP_ID"] = ""
    for market in markets:
        sample(*market)

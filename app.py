"""Local browser API. A single worker owns the Ollama queue."""

import os
from time import time
from src import progress
from src.inference import retry_after
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime
import httpx
from dotenv import dotenv_values
from langgraph.types import Command
from starlette.applications import Starlette
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse, FileResponse
from starlette.routing import Route, Mount
from starlette.staticfiles import StaticFiles
from src.tools.budget import remaining
from src.graph import build, start, missing
from src.schemas import HiringRequest, SearchPlan
from src.config import CURRENCY

from src import storage
from src.explorer_api import routes as explorer_routes

graph = build(True, Path(__file__).with_name(".checkpoints.sqlite3"))
queue = ThreadPoolExecutor(max_workers=1)
runs = storage.history()
root = Path(__file__).parent
keys = ("ADZUNA_APP_ID", "ADZUNA_APP_KEY")
initial = {k: os.getenv(k, "") for k in keys}


def refresh():
    env = dotenv_values(root / ".env")
    for k in keys:
        os.environ[k] = (env.get(k, initial[k]) or "").strip()
    return missing()


def status(request):
    model = os.getenv("LLM_MODEL") or "llama3.2:3b"
    try:
        models = httpx.get(
            "http://127.0.0.1:11434/api/tags", timeout=3, trust_env=False
        ).json()["models"]
        online = any(m["name"] in (model, model + ":latest") for m in models)
    except Exception:
        online = False
    return JSONResponse(
        dict(
            model=model,
            online=online and not retry_after(),
            retry_after=retry_after(),
            missing=refresh(),
            remaining=remaining(),
        )
    )


PREFS = ("scout", "preferences")


def load_preferences():
    item = graph.store.get(PREFS, "workspace")
    if item is not None:
        return item.value
    legacy = storage.get("memory", "workspace", {})
    if legacy:
        save_preferences(legacy)
    return legacy


def save_preferences(value):
    graph.store.put(PREFS, "workspace", value)
    storage.query(
        "DELETE FROM documents WHERE kind=? AND key=?", ("memory", "workspace")
    )


def preferences(request):
    if request.method == "POST":
        if (
            request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
            or request.headers.get("content-type") != "application/json"
        ):
            return error("Local JSON only", 403)
        save_preferences({})
    return JSONResponse(load_preferences())


def execute(run, data):
    token = progress.observer.set(run)
    try:
        run.update(
            phase="running",
            operation="Reviewing request",
            started=time(),
            model_unavailable=False,
            warning=None,
            remaining=remaining(),
            eta_at=None,
        )
        batch_start = time()
        baseline = run["processed"]
        for event in graph.stream(data, run["cfg"], stream_mode="updates"):
            for name, delta in event.items():
                if name == "__interrupt__":
                    continue
                run["steps"].append(name)
                if name in ("intake", "clarify"):
                    run["operation"] = "Planning search"
                if name == "merge_analysis":
                    run["operation"] = "Checking coverage and preparing next step"
                    run["eta_at"] = None
                if name == "write_brief":
                    run["operation"] = "Saving report"
                if name == "fetch_postings":
                    batch_start = time()
                    baseline = run["processed"]
                    run["operation"] = (
                        "Analysing listings with Ollama"
                        if delta.get("postings")
                        else "Checking coverage"
                    )
                    run["found"] += len(delta.get("postings", []))
                if name == "analyse_batch":
                    run["processed"] += len(delta.get("batch_results", []))
                    done = run["processed"] - baseline
                    if done:
                        run["eta_at"] = (
                            time()
                            + (time() - batch_start)
                            * (run["found"] - run["processed"])
                            / done
                        )
        snapshot = graph.get_state(run["cfg"])
        state = snapshot.values
        run["notes"] = state.get("run_notes", [])
        if snapshot.interrupts:
            run.update(pause=snapshot.interrupts[0].value, phase="paused")
            return
        if not state["stats"]["n"]:
            run.update(
                phase="empty",
                error=run.get("warning")
                or "No relevant postings could be verified. Check search terms and run notes.",
            )
            return
        ids = {p["id"] for p in state["batch_results"] if p["relevant"]}
        sources = [
            {k: r.get(k) for k in ("title", "company", "location", "url")}
            for r in state["postings"]
            if r["id"] in ids
        ]
        if run.get("remember"):
            req = run["request"]
            approved = run["approved"]
            save_preferences(
                dict(
                    location=approved["location"],
                    country=approved["country_code"],
                    seniority=req["seniority"],
                    work_mode=req["work_mode"],
                    currency=req["currency"],
                ),
            )
        run.update(
            brief=state["brief"].model_dump(),
            stats=state["stats"],
            sources=sources,
            phase="done",
        )
    except Exception as exc:
        run.update(
            phase="error",
            error=f"Research stopped ({type(exc).__name__}). Check Ollama and retry.",
        )

    finally:
        progress.observer.reset(token)
        storage.put("run", run["id"], run)


def error(message, code=400):
    return JSONResponse({"error": message}, status_code=code)


async def submit(request):
    if (
        request.headers.get("content-type") != "application/json"
        or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
    ):
        return error("Local JSON requests only", 403)
    try:
        body = await request.json()
        uid = request.path_params.get("uid")
        if not uid:
            req = HiringRequest.model_validate(body)
            if not req.role.strip() or not req.location.strip():
                return error("Enter a role and location.")
            data, cfg = start(req)
            saved = load_preferences()
            if body.get("apply_memory") and saved:
                fields = [
                    k
                    for k in ("location", "currency", "work_mode", "seniority")
                    if saved.get(k) and getattr(req, k) == saved[k]
                ]
                if "location" in fields:
                    data["default_country"] = saved["country"]
                if fields:
                    data["run_notes"] = ["Used saved preferences: " + ", ".join(fields)]
            uid = data["run_id"]
            run = runs[uid] = dict(
                id=uid,
                remember=body.get("remember") is True,
                cfg=cfg,
                request=req.model_dump(),
                created=datetime.now().isoformat(),
                steps=[],
                found=0,
                processed=0,
            )
        else:
            run = runs.get(uid)
            if not run or run["phase"] != "paused":
                return error("This run is no longer waiting for input.", 409)
            pause = run["pause"]
            if "plan" in pause:
                if refresh():
                    return error(
                        "Add both Adzuna credentials to .env before searching."
                    )
                if not remaining():
                    return error(
                        "The local 25-call Adzuna limit has been reached.", 429
                    )
                plan = SearchPlan.model_validate(body)
                if plan.country_code not in CURRENCY or not all(
                    t.strip() for t in plan.title_variants
                ):
                    return error("Check country and title variants.")
                body = plan.model_dump()
                run["approved"] = body
            elif (
                not isinstance(body, list)
                or len(body) != len(pause["questions"])
                or not all(isinstance(a, str) for a in body)
            ):
                return error("Check your answers.")
            data = Command(resume=body)
    except ValueError:
        return error("Check the form fields and include 2–4 job titles for a plan.")
    run.update(phase="queued", pause=None, queued_at=time(), warning=None)
    storage.put("run", uid, run)
    queue.submit(execute, run, data)
    return JSONResponse({"id": uid})


async def read(request):
    uid = request.path_params.get("uid")
    # A retiring server can finish its worker after the new server has started.
    for key in [uid] if uid else list(runs):
        if runs.get(key, {}).get("phase") == "interrupted":
            saved = storage.get("run", key, {})
            if saved.get("phase") in {"done", "empty", "error", "paused"}:
                runs[key] = saved
    if uid:
        if uid not in runs:
            return error("Run unavailable. Start a new search.", 404)
        result = {k: v for k, v in runs[uid].items() if k != "cfg"}
        if result["phase"] in ("running", "queued"):
            now = time()
            result["elapsed"] = max(0, int(now - result.get("queued_at", now)))
            result["remaining"] = remaining()
            if result.get("eta_at") and result["found"] > result["processed"]:
                result["eta"] = max(0, round(result["eta_at"] - now))
        return JSONResponse(result)
    return JSONResponse(
        [
            dict(
                id=r["id"],
                request=r["request"],
                created=r["created"],
                phase=r["phase"],
                sample=r.get("sample", False),
                rating=r.get("stats", {}).get("rating"),
                count=r.get("stats", {}).get("n"),
                target=r.get("approved", {}),
            )
            for r in reversed(runs.values())
        ]
    )


def download(request):
    uid = request.path_params["uid"]
    name = request.path_params["name"]
    if runs.get(uid, {}).get("phase") not in ("done", "empty") or name not in (
        "brief.json",
        "brief.md",
        "evidence.json",
    ):
        return error("File unavailable", 404)
    path = Path("outputs") / uid / name
    return (
        FileResponse(path, filename=name)
        if path.is_file()
        else error("File missing", 404)
    )


app = Starlette(
    routes=[
        *explorer_routes(runs, queue),
        Route("/api/status", status),
        Route("/api/preferences", preferences, methods=["GET", "POST"]),
        Route("/api/runs", read),
        Route("/api/runs", submit, methods=["POST"]),
        Route("/api/runs/{uid}", read),
        Route("/api/runs/{uid}/resume", submit, methods=["POST"]),
        Route("/api/runs/{uid}/{name}", download),
        Mount("/", StaticFiles(directory=root / "frontend", html=True)),
    ]
)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)

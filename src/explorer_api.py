"""Separate read-only API for saved reports. Never sends data to Adzuna."""

from functools import partial
from asyncio import get_running_loop
from pathlib import Path
import json
from starlette.responses import JSONResponse, FileResponse
from starlette.routing import Route
from .explorer import dataset, review
from .ask import answer


def routes(runs, queue, root=Path("outputs")):
    bundles = {}
    for path in Path("samples").glob("*/explorer.json"):
        try:
            data = json.loads(path.read_text())
            bundles[data["id"]] = (data, path.parent / "brief.md")
        except (OSError, ValueError, KeyError, TypeError):
            continue

    async def catalog(request):
        saved = [
            dict(
                id=r["id"],
                created=r["created"],
                request=r["request"],
                target=r.get("approved"),
            )
            for r in reversed(runs.values())
            if r["phase"] == "done"
        ]
        for uid, (data, path) in bundles.items():
            if uid not in runs:
                saved.append(
                    dict(
                        id=uid,
                        created=data["created"],
                        request=dict(role=data["title"], location=data["location"]),
                        bundled=True,
                    )
                )
        return JSONResponse(saved)

    async def brief(request):
        uid = request.path_params["uid"]
        if uid in bundles:
            return FileResponse(bundles[uid][1], filename="brief.md")
        return JSONResponse({"error": "No bundled brief."}, 404)

    async def handle(request):
        uid = request.path_params["uid"]
        run = runs.get(uid)
        if uid not in bundles and (not run or run["phase"] != "done"):
            return JSONResponse({"error": "Choose a completed report."}, 404)
        try:
            data = dataset(run, root) if run else bundles[uid][0]
        except (OSError, ValueError, KeyError, TypeError):
            return JSONResponse(
                {
                    "error": "This report’s source evidence is missing or inconsistent. The original brief is still available."
                },
                409,
            )
        if request.method == "GET":
            return JSONResponse(data)
        if (
            request.headers.get("content-type") != "application/json"
            or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
        ):
            return JSONResponse({"error": "Use a local JSON request."}, 403)
        try:
            body = await request.json()
            text = body.get("text", "").strip()
            action = request.path_params["action"]
            ids = body.get("scope")
            known = {r["id"] for r in data["rows"]}
            if ids is not None and (not isinstance(ids, list) or not set(ids) <= known):
                raise ValueError
            if not text or len(text) > (800 if action == "ask" else 20000):
                raise ValueError
        except (TypeError, ValueError, AttributeError):
            return JSONResponse(
                {"error": "Check text length and selected listings."}, 400
            )
        if action == "review":
            return JSONResponse(review(text, data))
        if action != "ask":
            return JSONResponse({"error": "Unknown action."}, 404)
        result = await get_running_loop().run_in_executor(
            queue, partial(answer, text, data, ids)
        )
        return JSONResponse(result)

    return [
        Route("/api/explore", catalog),
        Route("/api/explore/{uid}/brief", brief),
        Route("/api/explore/{uid}", handle),
        Route("/api/explore/{uid}/{action}", handle, methods=["POST"]),
    ]

import json
import httpx
from ..inference import bounded

from .. import config, prompts, progress, storage
from ..llm import get_llm, structured
from ..schemas import SearchPlan
from ..state import State
from ..tools.adzuna import search_jobs, nationwide
from .intake import context, local_target, market


def plan(s, k):
    notes = []
    previous = s.get("search_plan")
    if k:
        prompt = prompts.BROADEN.format(
            n=s["stats"]["n"],
            target_n=previous.target_n,
            k=k,
            plan=previous.model_dump_json(),
        )
    else:
        prompt = prompts.PLAN + "\n" + json.dumps(context(s))
    prompt += "\nSupported markets: " + str(list(config.CURRENCY))
    cache_key = storage.model_key(SearchPlan, prompt)
    result = storage.read_model("plan", cache_key, SearchPlan)
    if result:
        notes.append(
            "Reused the same local plan from the last 24 hours. Review before collection."
        )
    else:
        result = structured(SearchPlan, prompt, notes)
        if (
            result
            and result.country_code in config.CURRENCY
            and all(t.strip() for t in result.title_variants)
        ):
            storage.save_model("plan", cache_key, result)
    role, place = local_target(s)
    known = market(place)
    confirm = False
    if not result:
        result = (
            previous.model_copy()
            if previous
            else SearchPlan(
                title_variants=[role, "Senior " + role],
                location=place,
                country_code=known or "zz",
            )
        )
        notes.append(f"Used rule-based plan for {place}.")
    if previous:
        result.country_code = previous.country_code
        result.target_n = previous.target_n
        result.single_page = previous.single_page
        if (
            nationwide(previous.country_code, previous.location)
            or result.location.count(",") > 1
        ):
            result.location = previous.location
    else:
        result.single_page = False
        if s.get("default_country") in config.CURRENCY and not s.get("clarifications"):
            known = s["default_country"]
            notes.append("Reused saved country for the same location: " + known)
        if known:
            if result.country_code != known:
                notes.append(
                    f"Used the requested market {known} instead of the proposed {result.country_code}."
                )
            result.country_code = known
            if nationwide(known, place):
                result.location = place
        elif result.country_code not in config.CURRENCY:
            confirm = True
            result.country_code = "zz"
            result.assumption = "Unsupported or unknown market. Select a supported country and check the location before searching."
            notes.append(result.assumption)
    titles = list(dict.fromkeys(t.strip() for t in result.title_variants if t.strip()))
    if not titles:
        titles = [s["request"].role]
    if len(titles) == 1:
        titles.append("Senior " + titles[0])
    result.title_variants = titles
    result.max_days_old = min(90, previous.max_days_old + 30) if previous else 30
    notes.append(f"Search attempt {k + 1}: " + result.model_dump_json())
    return dict(
        search_plan=result, retry_count=k, run_notes=notes, confirm_market=confirm
    )


def plan_search(s: State) -> dict:
    """Use clarified request to write an initial plan and stable analysis target."""
    update = plan(s, 0)
    p = update["search_plan"]
    update["target"] = dict(role=p.title_variants[0], location=p.location)
    if s["request"].currency and s["request"].currency.upper() != config.CURRENCY.get(
        p.country_code
    ):
        update["run_notes"].append("Showing local currency only. No FX conversion.")
    return update


def broaden_search(s: State) -> dict:
    """Read previous coverage and widen plan, retaining original target."""
    progress.update(operation="Widening search after limited matches")
    return plan(s, s["retry_count"] + 1)


def key(row):
    return tuple(
        (row.get(k) or "").strip().casefold() for k in ("title", "company", "location")
    )


def fetch_postings(s: State) -> dict:
    """Execute model-selected searches and append only new rows, notes and errors."""
    p = s["search_plan"]
    progress.update(
        operation="Ollama is choosing search terms", attempt=s.get("retry_count", 0) + 1
    )
    old = s.get("postings", [])
    seen = set(s.get("seen_ids", []))
    keys = set(map(key, old))
    rows, errors, notes = [], [], []

    def add(results):
        for row in results:
            if len(rows) >= limit:
                break
            if row["id"] in seen:
                continue
            seen.add(row["id"])
            if key(row) not in keys:
                keys.add(key(row))
                rows.append(row)

    limit = min(config.CAP - len(old), p.target_n, 50 if p.single_page else config.CAP)
    instruction = prompts.FETCH.format(plan=p.model_dump_json(), target_n=limit)
    if p.single_page:
        instruction += "\nChoose one approved title for one page. Call search_jobs exactly once with page=1 and results_per_page=50."
    history = [("user", instruction)]
    attempted = set()
    halt = False
    try:
        agent = get_llm().bind_tools([search_jobs])
        for _ in range(1 if p.single_page else 6):
            reply = bounded(lambda: agent.invoke(history), 35)
            if not reply.tool_calls:
                if not attempted:
                    errors.append("Model did not propose a job search.")
                break
            history.append(reply)
            for call in reply.tool_calls[:6]:
                args = call["args"]
                title = str(args.get("what", "")).strip()
                location = str(args.get("where", "")).strip()
                if (
                    call["name"] != "search_jobs"
                    or not title
                    or not location
                    or args.get("country", p.country_code) != p.country_code
                ):
                    raise ValueError("Invalid tool call")
                if p.single_page:
                    if title.casefold() not in {v.casefold() for v in p.title_variants}:
                        raise ValueError("Unapproved title")
                    location = p.location
                if nationwide(p.country_code, p.location):
                    location = p.location
                page = 1 if p.single_page else int(args.get("page", 1))
                signature = (title.casefold(), location.casefold(), page)
                if signature in attempted:
                    break
                attempted.add(signature)
                progress.update(
                    operation=f"Searching for {title} in {location} · page {page}"
                )
                result = search_jobs.invoke(
                    dict(
                        what=title,
                        where=location,
                        country=p.country_code,
                        page=page,
                        results_per_page=50
                        if p.single_page
                        else int(args.get("results_per_page", 50)),
                        max_days_old=p.max_days_old,
                    )
                )
                add(result["results"])
                progress.update(
                    operation="Checking search results",
                    warning=result.get("error"),
                    collected=len(old) + len(rows),
                )
                notes.append(
                    f"Model search: {title} in {location}, page {page}, {len(result['results'])} ads, {len(rows)} new unique this round. "
                    + ("Cache hit." if result.get("cached") else "")
                )
                if result.get("error"):
                    errors.append(result["error"])
                    halt = result.get("halt", False) or any(
                        x in result["error"]
                        for x in (
                            "BudgetExhausted",
                            "401",
                            "403",
                            "429",
                            "Missing Adzuna",
                        )
                    )
                history.append(
                    dict(
                        role="tool",
                        tool_call_id=call["id"],
                        content=json.dumps(
                            dict(
                                count=len(result["results"]),
                                total=len(rows),
                                error=result.get("error"),
                            )
                        ),
                    )
                )
                if p.single_page or halt or len(rows) >= limit or len(errors) >= 2:
                    break
            else:
                if len(reply.tool_calls) <= 6:
                    continue
            break
    except httpx.TimeoutException:
        halt = True
        errors.append(
            "Ollama did not respond. Search stopped to protect your Adzuna budget. Check Connections before trying again."
        )
    except Exception as exc:
        errors.append("Search stopped: " + type(exc).__name__)
    if errors and not rows:
        halt = True
    if errors:
        progress.update(warning=errors[-1])
    return dict(
        postings=rows,
        seen_ids=sorted(seen),
        halt_search=halt,
        errors=errors,
        run_notes=notes + errors,
    )

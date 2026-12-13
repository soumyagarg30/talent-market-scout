from datetime import UTC, datetime
import json
from .. import storage, progress
import os

import httpx
from langchain.tools import tool
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from ..config import CURRENCY
from ..analysis.pay import unit
from .budget import remaining


COUNTRIES = {
    "in": {"india"},
    "us": {"us", "usa", "united states", "united states of america"},
    "gb": {"uk", "gb", "united kingdom"},
    "de": {"germany"},
    "fr": {"france"},
    "au": {"australia"},
    "ca": {"canada"},
}


def nationwide(country, location):
    return location.strip().casefold() in COUNTRIES.get(country, set())


class Unavailable(Exception):
    pass


def retry_notice(state):
    progress.update(
        operation="Retrying Adzuna once",
        warning="Temporary network or server error. One retry pending.",
    )


class Temporary(Exception):
    pass


@retry(
    retry=retry_if_exception_type((Temporary, httpx.TimeoutException)),
    stop=stop_after_attempt(2),
    before_sleep=retry_notice,
    wait=wait_exponential(),
    reraise=True,
)
def fetch(url, params):
    left = remaining(reserve=True)
    progress.update(remaining=left, operation="Waiting for Adzuna")
    response = httpx.get(url, params=params, timeout=15)
    if response.status_code in (429, 503) or (
        response.status_code >= 500 and response.headers.get("Retry-After")
    ):
        raise Unavailable(response.status_code)
    if response.status_code >= 500:
        raise Temporary(response.status_code)
    response.raise_for_status()
    return response.json()["results"]


def normalise(row, country=None):
    result = {
        k: row.get(k)
        for k in (
            "title",
            "description",
            "created",
            "salary_min",
            "salary_max",
            "contract_type",
        )
    }
    result.update(
        id=str(row["id"]),
        url=row.get("redirect_url"),
        salary_is_predicted=str(row.get("salary_is_predicted")).lower()
        not in ("0", "false"),
    )
    periods = [
        str(row[k]).strip().lower()
        for k in ("period", "salary_period", "salary_unit")
        if row.get(k) is not None
    ]
    currencies = {
        str(row[k]).strip().upper()
        for k in ("currency", "salary_currency")
        if row.get(k)
    }
    result["period"] = periods[0] if periods else "annual"
    result["currency"] = next(iter(sorted(currencies)), CURRENCY.get(country))
    if len({unit(v) for v in periods}) > 1 or not unit(result["period"]):
        result["pay_excluded"] = "Unknown or conflicting pay periods"
    if len(currencies) > 1 or country and result["currency"] != CURRENCY.get(country):
        result["pay_excluded"] = "Incompatible currency"
    for key in ("company", "location", "category"):
        result[key] = (row.get(key) or {}).get(
            "label" if key == "category" else "display_name"
        )
    return result


@tool
def search_jobs(
    what: str,
    where: str,
    country: str = "in",
    max_days_old: int = 30,
    page: int = 1,
    results_per_page: int = 50,
) -> dict:
    """Find Adzuna jobs by title (what), city/region (where), country (in/us/gb/au/ca/de/fr),
    age limit in days, one-based page and results_per_page (1–50)."""
    if country not in CURRENCY or page < 1 or not 1 <= results_per_page <= 50:
        return {"error": "Invalid market or pagination", "results": []}
    key = json.dumps(
        [
            "period-v2",
            country,
            what.strip().casefold(),
            where.strip().casefold(),
            max_days_old,
            page,
            results_per_page,
        ]
    )
    national = nationwide(country, where)
    if national:
        key = "national:" + key
    saved = storage.cached(key)
    if saved:
        return {**saved, "cached": True}
    if not all(os.getenv(k) for k in ("ADZUNA_APP_ID", "ADZUNA_APP_KEY")):
        return {"error": "Missing Adzuna credentials", "results": []}
    try:
        rows = fetch(
            f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}",
            dict(
                what=what,
                **({} if national else {"where": where}),
                max_days_old=max_days_old,
                results_per_page=results_per_page,
                app_id=os.environ["ADZUNA_APP_ID"],
                app_key=os.environ["ADZUNA_APP_KEY"],
            ),
        )
        entry = {
            "at": datetime.now(UTC).isoformat(),
            "results": [
                normalise(r, country) for r in rows if r.get("id") and r.get("title")
            ],
        }
        storage.put("page", key, entry)
        return {**entry, "cached": False}
    except Exception as exc:
        code = (
            exc.args[0]
            if isinstance(exc, (Temporary, Unavailable))
            else getattr(getattr(exc, "response", None), "status_code", "")
        )
        message = {
            429: "Adzuna rate limit reached (429). Wait before trying again.",
            503: "Adzuna is temporarily unavailable (503). Try again later.",
            401: "Adzuna rejected the credentials (401). Check Connections.",
            403: "Adzuna denied access (403). Check Connections.",
        }.get(code, f"Adzuna {type(exc).__name__} {code}".strip())
        progress.update(warning=message)
        return {"error": message, "results": [], "halt": True}

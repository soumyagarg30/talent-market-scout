"""Collect one page per selected playbook market, with no HTTP retries."""

from tenacity import stop_after_attempt
from src.tools import adzuna
from src.tools.budget import remaining

markets = [
    ("Data Analyst", "Bangalore", "in"),
    ("Software Engineer", "Austin, TX", "us"),
]

if __name__ == "__main__":
    adzuna.fetch = adzuna.fetch.retry_with(stop=stop_after_attempt(1))
    for role, place, country in markets:
        result = adzuna.search_jobs.invoke(
            dict(what=role, where=place, country=country)
        )
        print(place, result.get("error", "OK"), len(result["results"]), remaining())

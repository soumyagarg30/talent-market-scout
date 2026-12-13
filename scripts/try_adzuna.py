"""One request only, including on timeouts and rate limits."""

from tenacity import stop_after_attempt
from src.tools import adzuna
from src.tools.budget import remaining

if __name__ == "__main__":
    adzuna.fetch = adzuna.fetch.retry_with(stop=stop_after_attempt(1))
    response = adzuna.search_jobs.invoke(dict(what="data analyst", where="bangalore"))
    print(response.get("error", "OK"), len(response["results"]), "listings")
    for row in response["results"][:3]:
        print(row["title"], row["company"], row["location"])
    print(remaining(), "local calls left")

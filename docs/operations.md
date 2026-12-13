# Configuration and operations

[Quick start](../README.md) · [Report methodology](methodology.md)

## Collection limits

Scout counts each HTTP attempt against a local budget of 25. The browser, CLI and verification script share the counter in `.adzuna.sqlite3`. It persists across restarts and excludes activity from other installations.

| Setting | Default behaviour |
| --- | --- |
| Credentials | Set `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` in `.env`. Connections checks that both values are present. Adzuna validates them on the first live request. |
| Search scope | One page of up to 50 ads per attempt. Disable the single-page option for multiple pages. Nationwide queries omit the city filter. |
| Coverage | Up to two broader searches if relevant results fall below `MIN_POSTINGS` (default 15) or the requested count, whichever is lower. |
| Retries | HTTP 429 and 503 stop collection. Timeouts and other server errors allow one retry unless the server requests a delay. |
| Cache | Matching search pages, validated plans and per-listing extractions are reusable for 24 hours. Model or prompt changes invalidate inference reuse. |

### Command line

The CLI uses the same graph as the browser. Run this command from the project root to enable plan approval before collection.

```sh
REQUIRE_PLAN_APPROVAL=true python cli.py "Data Analyst" "Bangalore" --seniority senior --work_mode hybrid --currency INR
```

The optional credential check, `python -m scripts.try_adzuna`, can spend one request.

## Execution and storage

Each request uses a fresh thread ID. The browser uses SQLite checkpoints and a persistent LangGraph SqliteStore for opt-in preferences and the CLI uses MemorySaver. An interrupt suspends execution until `Command(resume=answers)` arrives on that thread. The pause node restarts from the beginning and records answers after interrupt returns. Two rounds are allowed. The browser always asks for plan approval. `REQUIRE_PLAN_APPROVAL` enables it for CLI runs. Completed browser runs and pending questions survive a restart. A worker interrupted mid-computation is marked interrupted. Start another search to reuse recent matching pages.

### Preferences and concurrency

Set `SCOUT_WORKERS` in `.env` to control parallel analysis batches (1–8). The default of one protects local memory. Browser runs use a single queue.

Select Remember on a new search. After a successful run, the approved location and country, preferred currency, work mode and seniority are stored locally. Scout pre-fills the next form and uses the saved country only for the same location. Check run notes for applied preferences. Forget preferences clears future defaults while retaining research history. This is a single-user localhost workspace. Keep the SQLite files, .env and outputs private.

## Refreshing the samples

The bundled reports reflect an earlier extraction workflow. To collect new snapshots, work in a separate clone so the reference files stay intact.

1. Configure Adzuna and start Ollama.
2. Run `python -m scripts.collect` to fetch one page per market. This consumes up to two requests.
3. Run `python -m scripts.run_samples` within 24 hours. This step uses cached pages with additional Adzuna requests disabled.
4. Restart Scout to load the imported runs into History.

## Recovery when Ollama stalls

Planning, tool selection and brief generation each have a 35-second deadline per model call. Listing extraction allows 75 seconds per batch call. If Ollama times out, Scout stops waiting, ignores late results and skips further model calls for that active browser step. A 30-second cooldown protects subsequent requests. After that interval the next request can try Ollama again. The Connections check confirms model installation and service access, not generation speed.

Scout can fall back to a rule-based plan, literal extraction or a calculated brief. If search tool selection times out, collection stops to protect the Adzuna budget. Review the run notes before retrying. The app never terminates the system-wide Ollama service automatically. A timed-out inference may continue on the model server. If the runner stays stuck in Stopping, restart Ollama and reopen the pending plan from History.

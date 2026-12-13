# Talent Market Scout

Turn a role and location into a hiring brief from Adzuna job ads.
Resolve ambiguity before searching and inspect the evidence behind each result.
Download Markdown or JSON from the browser, or run the same graph from a terminal.

[One-page write-up](docs/Scout-Write-up.pdf) · [Architecture](src/graph.py) · [Clear request](samples/bangalore/brief.md) · [Clarified request](samples/austin/brief.md)

## Run locally

Use Python 3.11+ and start [Ollama](https://ollama.com/) on localhost. Check installed models with `ollama list`. If needed, install the default with `ollama pull llama3.2:3b`. The configured fallback tag llama3.2:latest is an alias for the same model on this Mac. Use a different installed model in FALLBACK_MODEL if desired.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
python app.py
```

Open [Scout](http://127.0.0.1:8000). Enter a job title and location, clarify if prompted and review the titles, region and sample size. Planning uses local inference and needs no credentials. On smaller machines, reduce the target count for a faster first run. History stores completed reports and pending approvals across restarts.

## Explore the saved data

Open [Explore](http://127.0.0.1:8000/explore.html) after starting the server. The included Bangalore and Austin snapshots work without Adzuna keys. Each completed report also has its own explorer. All five tools use the same set of relevant listings. No new Adzuna calls are made in Explore.

- Check a hiring budget, seniority, location, work mode and required skills against observed ads.
- Compare a baseline and alternative offer, including the exact listings gained or lost.
- Ask questions with citations. Install the local embedding model with `ollama pull nomic-embed-text` for semantic retrieval. The local chat model selects supporting passages.
- Review a job description and save an edited draft.
- Follow skill connections to shared listings or test a pair in the simulator.

Read the [calculation rules and limitations](docs/explorer.md) and [interview walkthrough](docs/demo.md). For the explorer interaction suite use Node 22+ with jsdom 26 available and run `node tests/explorer.cjs`. Run `python -m pytest -q` for the backend tests.

## Live searches

A shared local limit of 25 Adzuna HTTP attempts includes retries, CLI, browser and the one-call verification script. The counter in .adzuna.sqlite3 persists across restarts without automatic reset. Keep this file in place. Calls from other installations or the portal are outside this count. A single search can use multiple calls.

Get an app ID and key from [Adzuna](https://developer.adzuna.com/). Set ADZUNA_APP_ID and ADZUNA_APP_KEY in .env, then choose Connections → Check again. The server checks that both fields are populated. The actual request verifies them. Adzuna receives job queries. Request interpretation, posting analysis and narrative generation run locally. Missing credentials block collection. Recent matching pages are reused for 24 hours. The default browser search uses one page of up to 50 ads per attempt. Low relevance can trigger two wider attempts, each with up to two HTTP requests including retries. Nationwide searches use the country endpoint without a city filter. HTTP retries still count against the cap. Uncheck the single-page option for model-directed multi-page searches.

```sh
python -m scripts.try_adzuna
python cli.py "Data Analyst" "Bangalore" --seniority senior --work_mode hybrid --currency INR
python -m pytest -q
```

The CLI and web interface share src/graph.py. Each request uses a fresh thread ID. The browser uses SQLite checkpoints and a persistent LangGraph SqliteStore for opt-in preferences and the CLI uses MemorySaver. An interrupt suspends execution until Command(resume=answers) arrives on that thread. The pause node restarts from the beginning and records answers after interrupt returns. Two rounds are allowed. The browser always asks for plan approval. REQUIRE_PLAN_APPROVAL enables it for CLI runs. Completed browser runs and pending questions survive a restart. A worker interrupted mid-computation is marked interrupted. Start another search to reuse recent matching pages.

## Workspace memory

Set SCOUT_WORKERS in .env to control parallel analysis batches (1–8). The default of one protects local memory. Browser runs use a single queue.

Select Remember on a new search. After a successful run, the approved location and country, preferred currency, work mode and seniority are stored locally. Scout pre-fills the next form and uses the saved country only for the same location. Check run notes for applied preferences. Forget preferences clears future defaults while retaining research history. This is a single-user localhost workspace. Keep the SQLite files, .env and outputs private.

## Real samples

The [Bangalore analyst brief](samples/bangalore/brief.md) and [Austin-area engineering brief](samples/austin/brief.md) use Adzuna pages collected on 12 December 2026. Each folder includes the brief in JSON, clarification record and source links. On a fresh clone, open Explore to inspect the bundled reports. History shows your own local runs.

To collect the two pages on another installation, run `python -m scripts.collect` with credentials. This uses at most two new calls. Run `python -m scripts.run_samples` within 24 hours to process the cached pages through local Ollama, with additional Adzuna requests disabled. Restart the web server after importing samples. The included snapshots used mixed literal and model extraction. Scout reuses matching plans and validated individual extractions for 24 hours, even when listings change order. Model, prompt and request changes invalidate reuse. Browser approval is still required. Other batches use Ollama with literal checks as fallback. Short descriptions limit skill recall. Salary bands are descriptive quartiles of the disclosed ranges’ midpoints. They may reflect different experience levels.

For frontend component tests install jsdom 26 locally and pipe the saved samples into the harness after running the sample script.

```sh
python -c 'from src.storage import history;import json;print(json.dumps([r for r in history().values() if r.get("sample")]))' | node tests/frontend.cjs
```

## Architecture

Generated with `build().get_graph().draw_mermaid()` for the default CLI path. The web app adds approve_plan between plan_search and fetch_postings.

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	intake(intake)
	clarify(clarify)
	plan_search(plan_search)
	fetch_postings(fetch_postings)
	broaden_search(broaden_search)
	analyse_batch(analyse_batch)
	merge_analysis(merge_analysis)
	write_brief(write_brief)
	render_outputs(render_outputs)
	approve_plan(approve_plan)
	dispatch(dispatch)
	__end__([<p>__end__</p>]):::last
	__start__ --> intake;
	analyse_batch --> merge_analysis;
	approve_plan --> fetch_postings;
	broaden_search --> fetch_postings;
	clarify --> intake;
	dispatch -.-> analyse_batch;
	dispatch -.-> merge_analysis;
	fetch_postings --> dispatch;
	intake -.-> clarify;
	intake -.-> plan_search;
	merge_analysis -.-> broaden_search;
	merge_analysis -.-> write_brief;
	plan_search -.-> approve_plan;
	plan_search -.-> fetch_postings;
	write_brief --> render_outputs;
	render_outputs --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

- frontend/ contains the responsive HTML, CSS and JavaScript client. app.py provides the Starlette API and a local job queue.
- src/state.py and schemas.py define shared state and validated outputs.
- src/nodes handles intake, interrupts, collection, parallel extraction and reporting. src/prompts.py holds the runtime instructions.
- src/tools/adzuna.py stops on HTTP 429 or 503 and retries timeouts and other temporary server errors once unless the server requests a delay. Failed requests never trigger wider searches. The model selects searches over up to six rounds per plan.
- src/analysis computes counts, pay and outlook. src/config.py controls coverage and batch limits.
- outputs/&lt;run_id&gt; contains brief.md, brief.json and evidence.json with job URLs, extracted items and aggregate statistics. Keep this directory private.
- tests/test_scout.py covers offline routes, retries, malformed responses, partial results, batching and data checks.

## Reading the brief

When Ollama rejects an exact title or a standard seniority variant, Scout checks the excerpt for conflicting vacancy titles, course adverts and AI training tasks. It counts a matching title if these checks find no conflict. The summary reports how many matches relied on this rule. Review the original vote in `extractor_relevant` and the decision in `relevance_reason` in evidence.json. Title evidence alone cannot establish duties. These checks use English phrases and can miss ambiguous or misleading ads.

| Confidence | Rule |
|---|---|
| High | At least 30 supporting postings and ratio ≥ 40% |
| Medium | At least 10 supporting postings when High does not apply |
| Low | Fewer than 10 supporting postings |

Demand uses relevant divided by analysed postings. Other topics use the share of relevant postings disclosing pay, skills or employer. Pay counts exclude predictions and IQR outliers. Disclosure is measured before trimming. The suggested annual band requires at least three retained values. The tool treats Adzuna ranges as annual. Explicit hourly and monthly inputs use 2,080 and 12 as multipliers.

Outlook uses three ratios among relevant ads. Freshness counts ads from the last seven days among dated listings. Employer breadth divides distinct employers by named listings. Concentration measures the top three employers’ share of named listings. At least 10 relevant ads and 60% coverage for both dates and employers are required for an evidence-based outlook.

| Outlook | Rule |
|---|---|
| Hard to fill | Freshness ≥ 40%, breadth ≥ 50% and concentration ≤ 50% |
| Favourable | Freshness below 20% and concentration ≥ 60% |
| Competitive | Other covered samples, or a low-confidence planning assumption for sparse nonempty samples |
| No rating | Zero verified matches |

Single-page outlook confidence is capped at Medium. These thresholds are uncalibrated heuristics. Salary disclosure affects pay evidence only.

## Limits and next steps

Supported markets are IN, US, GB, AU, CA, DE and FR. Check the plan if a country is unsupported. Local currency only. Preferences guide the model and are not strict filters. Coverage requires 15 unique relevant postings or the requested count if smaller. Broader searches may mix nearby markets. Matching on title, company and location can merge distinct openings. Extraction sees at most 1,200 description characters. The report checks quantitative fields against their corresponding metrics. Inspect evidence before using the report. Demand alone cannot establish talent supply.

Next steps include comparing outlook with observed hiring outcomes and measuring extraction accuracy on manually reviewed ads. See the [write-up](docs/writeup.md) and [demo script](docs/demo.md).

## Recovery when Ollama stalls

Planning, tool selection and brief generation each have a 35-second deadline per model call. Listing extraction allows 75 seconds per batch call. If Ollama times out, Scout stops waiting, ignores late results and skips further model calls for that active browser step. A 30-second cooldown protects subsequent requests. After that interval the next request can try Ollama again. The Connections check confirms model installation and service access, not generation speed.

Scout can fall back to a rule-based plan, literal extraction or a calculated brief. If search tool selection times out, collection stops to protect the Adzuna budget. Review the run notes before retrying. The app never terminates the system-wide Ollama service automatically. A timed-out inference may continue on the model server. If the runner stays stuck in Stopping, restart Ollama and reopen the pending plan from History.

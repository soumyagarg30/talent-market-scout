# Talent Market Scout

Talent Market Scout helps recruiters assess hiring demand, advertised pay and skill requirements for a role in a specific market. It searches Adzuna, checks each listing for relevance and produces a brief with sample sizes, confidence ratings and links to the underlying ads.

[Technical overview (PDF)](docs/Scout-Write-up.pdf) · [Architecture](#architecture) · [Quick start](#quick-start) · [Report methodology](docs/methodology.md)

## Sample reports

| Hiring request | Relevant ads | Employers | Usable salaries | Median annual pay | Hiring outlook |
| --- | ---: | ---: | ---: | ---: | --- |
| [Data Analyst, Bangalore](samples/bangalore/brief.md) | 46 of 49 | 40 | 6 | INR 1,275,000 | Competitive |
| [Software Engineer, Austin area](samples/austin/brief.md) | 49 of 50 | 25 | 6 | USD 169,000 | Hard to fill |

Both snapshots use Adzuna listings collected on 12 December 2026. Each median rests on just six salary disclosures. In the Austin sample, 36 of the 49 matches were in Bee Cave. These figures describe the sampled ads and should be interpreted at the regional level.

The [Austin clarification record](samples/austin/questions.md) shows how the original request, “Engineer in Texas,” became a search for software engineers around Austin. The [Bangalore request](samples/bangalore/questions.md) went directly to planning.

## Quick start

Use Python 3.11 or later. The following commands work in a macOS or Linux shell.

```sh
git clone https://github.com/soumyagarg30/talent-market-scout.git
cd talent-market-scout
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
python app.py
```

**Explore without credentials.** Open [Explore](http://127.0.0.1:8000/explore.html) and select the Austin report. In **Feasibility**, ignore pay, leave other filters unrestricted and select C++ and Python. Four ads mention both. Choose **Compare a change** and remove Python to see the two additional ads that mention C++.

**Run a live search.** Start [Ollama](https://ollama.com/) and install the local models in a second terminal.

```sh
ollama pull llama3.2:3b
ollama pull nomic-embed-text  # Optional, for semantic retrieval in Ask Scout
```

1. Add your [Adzuna credentials](https://developer.adzuna.com/) to `.env` as `ADZUNA_APP_ID` and `ADZUNA_APP_KEY`.
2. Open [Scout](http://127.0.0.1:8000), select **Connections** and choose **Check again**.
3. Enter a role and location. Answer any clarification questions, review the proposed titles and geography, then approve collection. A target of 15 ads is a practical first run.

> **Request budget** — Each installation tracks up to 25 Adzuna HTTP attempts, including retries. One search can use multiple attempts. Exploring saved reports uses none.

## Architecture

```mermaid
flowchart TD
    intake[Hiring request] --> clear{Scope clear?}
    clear -->|No| clarify[Ask for clarification]
    clarify -->|Resume same thread| intake
    clear -->|Yes| plan[Plan search]
    plan -->|Browser or approval required| approve[Review plan]
    plan -->|CLI without approval| fetch[Fetch and deduplicate ads]
    approve --> fetch
    fetch --> dispatch{New ads?}
    dispatch -->|Yes| analyse[Analyse batches]
    dispatch -->|No| merge[Merge evidence]
    analyse --> merge
    merge --> coverage{Enough relevant ads?}
    coverage -->|No and retry available| broaden[Broaden search]
    broaden --> fetch
    coverage -->|Yes or stop condition reached| brief[Validate and export brief]
```

| Component | Responsibility |
| --- | --- |
| [Web application](app.py) | Starlette serves the [browser interface](frontend/), queues research and exposes reports. |
| [Workflow](src/graph.py) | LangGraph routes [typed state](src/state.py) through clarification, approval, collection and reporting. SQLite checkpoints preserve paused browser sessions. |
| [Collection](src/nodes/search.py) | Ollama selects queries through a LangChain [Adzuna tool](src/tools/adzuna.py). Python validates arguments and enforces the call budget. |
| [Analysis](src/nodes/analysis.py) | Workers classify new listings in batches of four. Python joins results by ID and [calculates the metrics](src/analysis/). |
| [Reporting](src/nodes/report.py) | Pydantic [schemas](src/schemas.py) define the output. Field-level checks compare numerical claims with computed statistics. |

**Why check coverage after analysis?** A page of keyword matches may contain few relevant roles. Scout can broaden twice if fewer than 15 relevant listings remain, or fewer than the requested target when it is smaller. A service failure stops collection. The report retains any evidence already gathered.

## Working with a report

Each completed run saves a readable brief (`brief.md`), structured results (`brief.json`) and the supporting listings and classifications (`evidence.json`) under `outputs/<run_id>/`.

| Explore tool | Question it answers |
| --- | --- |
| Feasibility | Which ads meet the proposed budget, location, work mode, seniority and skill requirements? |
| Compare a change | Which specific ads enter or leave the matched set when a requirement changes? |
| Skill graph | Which skills appear together, and how many ads support each connection? |
| Ask Scout | Which employers or excerpts support an answer within the selected listings? |
| JD review | Which requirements need clarification, and how often do the requested skills appear together? |

See the [worked example](docs/demo.md) and [Explore calculations](docs/explorer.md). The hiring outlook estimates employer competition from posting activity. It cannot measure candidate availability or predict time to hire.

## Development and testing

Run the Python tests from the activated environment. The Explore tests also require Node.js 22+ and jsdom 26.

```sh
python -m pytest -q
npm install --no-save --package-lock=false jsdom@26
node tests/explorer.cjs
```

For the dashboard test, first [import the sample runs](docs/operations.md#refreshing-the-samples), then run the following command.

```sh
python -c 'from src.storage import history;import json;print(json.dumps([r for r in history().values() if r.get("sample")]))' | node tests/frontend.cjs
```

## Configuration and privacy

Scout runs locally for one user. Adzuna receives search queries. Ollama processes listings locally. Keep `.env`, SQLite files and `outputs/` private. See [configuration and operations](docs/operations.md) for CLI usage, caching, concurrency, saved preferences and failure recovery.

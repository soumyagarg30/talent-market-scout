# Talent Market Scout

## Architecture

A LangGraph StateGraph turns a hiring request into a local Markdown and JSON brief. The planner produces title variants and a market. A tool-bound model selects searches in both modes. The default limits each attempt to one page. Python removes duplicate IDs and repeated title, employer and location combinations. When fewer than 15 unique ads match the role (or fewer than the requested count for smaller targets), the graph can widen the search twice, extending the window to 60 and then 90 days.

Workers classify relevance, skills and seniority in batches of four to fit the local Ollama context window, capped at 500 ads. Python joins results by ID, counts each skill once per posting and calculates annual pay quartiles after excluding estimates and trimming outliers. The writer receives computed facts. Python controls confidence, sample sizes, recommendations and the outlook rating.

## Human-in-the-loop

An ambiguous request pauses before planning. The client resumes the same SQLite-backed browser thread with answers. A second round handles unresolved questions. Remaining assumptions appear in run notes. Browser plan approval allows edits before collection. Opt-in memory saves location, country, currency, seniority and work mode. History and pending approvals survive server restarts.

## Failure modes

Rate limits and 503 responses stop collection immediately. Timeouts and other server errors get at most one retry. Plans and validated results for each listing are cached for 24 hours. Each batch has one required field per listing. Code maps these fields to provider IDs. Scout skips clarification inference when it cannot change the next question. Elapsed time starts at submission or resume. The estimate covers only the current analysis round and uses observed throughput. Partial results survive. Invalid structured extraction gets feedback and a fallback model. Failed batches use literal title and skill checks. The model selects a lead topic. Python renders and checks each metric against the underlying statistics. Hourly pay assumes 2,080 hours per year, weekly pay 52 weeks and monthly pay 12 months. Conflicting periods and incompatible currencies are excluded.

Short snippets miss skills. Broader searches change geography. The outlook measures competition among employers indirectly and cannot estimate candidate supply. Missing pay stays unavailable. The Bangalore and Austin-area samples use one real page each. Both had only six usable salaries. Most Austin-area matches were in Bee Cave.

## What's next

Compare extraction against manually reviewed ads, validate outlook against hiring outcomes and review the geographic scope of broad queries.

# Research explorer

The explorer is a separate client and read-only API. It loads one completed report by ID, joins relevant analysis to postings by ID and validates the posting and pay counts. It never calls a jobs tool. Browsers keep scenarios, draft text and chat in the current page. Switching reports or reloading clears them. The two sample exports under samples contain job excerpts, derived fields and public listing links collected on 12 December 2026. They travel with the local assignment archive. No credentials or private research database are included.

## Offer and scenario calculations

Each ad receives an outcome for every active constraint. Pay passes if the budget covers the annual midpoint. The same predicted-pay exclusion and inclusive IQR fence as the original report apply. Seniority and workplace are exact label checks. Workplace is inferred from explicit keywords, and seniority is inherited from the agent. Location matches an individual listing label. A skill filter tests extracted mentions. When the entire skill list is empty the skill check is unknown.

Any failed check puts the listing outside. Otherwise a missing observation puts it in unknown. Only listings that pass every check count as aligned. The percentage uses all relevant listings. The initial median budget is a starting point you can clear. All constraints are editable. Scenario changes use set differences over the same posting IDs, so even changes with zero net gain can expose different ads. This cannot predict applications, time to hire or supply.

## Ask Scout

The browser can restrict a follow-up to cited IDs. The API rejects IDs outside the selected report. Python handles supported salary, skill, location, employer and count questions. This is a limited intent matcher. Check the displayed evidence when combining several conditions. General questions use a weighted combination of token overlap and cosine similarity from local Nomic embeddings. The four highest qualifying excerpts provide candidate passages. Ollama selects indices. The server validates the indices and displays original text, so generated prose cannot introduce a new salary or fabricated quote. If models are unavailable, keyword and extractive fallbacks are labelled. An excerpt may be relevant without completely answering a question.

## Draft review

The review uses explicit patterns, aliases and recorded skills. It flags possible missing information, checks for selected vague or exclusionary phrases, counts the joint skill mentions and proposes editable language. Salary and work arrangements remain placeholders if absent. This is a drafting aid. It does not determine compliance or whether a requirement is essential.

## Skill graph

Skill occurrences are unique within an ad. Each pair receives one edge contribution per shared posting. Jaccard similarity divides the number containing both by the number containing either skill. The graph shows up to eight neighbours and the list includes every qualifying connection. A perfect association can be based on one ad. Raise the minimum shared count and check the underlying listings.

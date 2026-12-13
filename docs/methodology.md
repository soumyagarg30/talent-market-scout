# How to interpret a brief

[Quick start](../README.md) · [Explore calculations](explorer.md)

## Relevance

When Ollama rejects an exact title or a standard seniority variant, Scout checks the excerpt for conflicting vacancy titles, course adverts and AI training tasks. It counts a matching title if these checks find no conflict. The summary reports how many matches relied on this rule. Review the original vote in `extractor_relevant` and the decision in `relevance_reason` in `evidence.json`. Title evidence alone cannot establish duties. These checks use English phrases and can miss ambiguous or misleading ads.

## Confidence and compensation

| Confidence | Rule |
|---|---|
| High | At least 30 supporting postings and ratio ≥ 40% |
| Medium | At least 10 supporting postings when High does not apply |
| Low | Fewer than 10 supporting postings |

Demand uses relevant divided by analysed postings. Other topics use the share of relevant postings disclosing pay, skills or employer. Pay counts exclude predictions and IQR outliers. Disclosure is measured before trimming. The suggested annual band requires at least three retained values. The tool treats Adzuna ranges as annual. Hourly, weekly and monthly rates use annual multipliers of 2,080, 52 and 12 respectively.

## Hiring outlook

The outlook uses three ratios among relevant ads. Freshness counts ads from the last seven days among dated listings. Employer breadth divides distinct employers by named listings. Concentration measures the top three employers’ share of named listings. At least 10 relevant ads and 60% coverage for both dates and employers are required for an evidence-based outlook.

| Outlook | Rule |
|---|---|
| Hard to fill | Freshness ≥ 40%, breadth ≥ 50% and concentration ≤ 50% |
| Favourable | Freshness below 20% and concentration ≥ 60% |
| Competitive | Other covered samples, or a low-confidence planning assumption for sparse nonempty samples |
| No rating | Zero verified matches |

Single-page outlook confidence is capped at Medium. These thresholds are uncalibrated heuristics. Salary disclosure affects pay evidence only.

## Scope and limitations

Supported markets are IN, US, GB, AU, CA, DE and FR. Check the plan if a country is unsupported. Local currency only. Preferences guide the model and are not strict filters. Coverage requires 15 unique relevant postings or the requested count if smaller. Broader searches may mix nearby markets. Matching on title, company and location can merge distinct openings. Extraction sees at most 1,200 description characters. The report checks quantitative fields against their corresponding metrics. Inspect evidence before using the report. Demand alone cannot establish talent supply.

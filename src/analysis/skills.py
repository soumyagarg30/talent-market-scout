from collections import Counter
import re

ALIAS_MAP = {
    v: canonical
    for canonical, variants in {
        "PostgreSQL": ["postgres", "postgresql", "psql"],
        "JavaScript": ["js", "javascript"],
        "Power BI": ["powerbi", "power bi"],
        "Excel": ["ms excel", "excel", "microsoft excel"],
        "SQL": ["sql"],
        "AWS": ["aws"],
        "C++": ["c++"],
        ".NET": [".net"],
        "C#": ["c#"],
        "Node.js": ["node.js", "nodejs"],
        "Python": ["python"],
    }.items()
    for v in variants
}


def canonicalise(skill: str) -> str:
    key = " ".join(skill.lower().strip(" \t,;:()!?").rstrip(".").split())
    return ALIAS_MAP.get(key, key.title())


def count_skills(lists: list) -> Counter:
    counts = Counter()
    for skills in lists:
        counts.update(sorted({canonicalise(s) for s in skills} - {""}))
    return counts


VOCABULARY = """SQL|Python|Power BI|Tableau|Excel|DAX|Power Query|Power Automate|ETL|Snowflake|BigQuery|Spark|Hadoop|Pandas|NumPy|SAS|Salesforce|SAP|Looker|Qlik|Alteryx|Databricks|Azure|AWS|GCP|Java|JavaScript|TypeScript|React|Angular|Node.js|C++|C#|.NET|Kotlin|Scala|Rust|Golang|Ruby|Kafka|Kubernetes|Docker|Terraform|Jenkins|Git|Linux|Oracle|PostgreSQL|MongoDB|Redis|MySQL|Spring Boot|REST|GraphQL|CI/CD|Machine Learning|Data Visualization|Data Analysis|Data Modeling|Distributed Systems|Microservices|Cloud Security|Infrastructure as Code|Agile|Scrum|A/B testing|Statistics|Financial Modeling|Swift|iOS|Android|Databases|Data Governance|Cloud Computing|Data Management|Data Warehousing|Business Intelligence|Testing|Data Quality|Google Cloud|Jira|API Security""".split(
    "|"
)
ALIAS_MAP.update({"ai": "AI"})
ALIAS_MAP.update({s.lower(): s for s in VOCABULARY})


def mentioned(term, text):
    return bool(
        term.strip()
        and re.search(
            r"(?<![\w+#])" + re.escape(term.strip()) + r"(?![\w+#])", text, re.I
        )
    )


def literal_facts(row, role):
    """Extract only explicit terms. Leave ambiguous titles to the model."""
    title = row["title"]
    text = title + " " + (row.get("description") or "")
    level = next(
        (
            level
            for level in ("intern", "junior", "lead", "senior", "mid")
            if mentioned(level, title)
        ),
        "unknown",
    )
    return dict(
        id=row["id"],
        skills=[s for s in VOCABULARY if mentioned(s, text)],
        seniority=level,
        relevant=mentioned(role, title) and not mentioned("AI Trainer", title),
        method="literal",
    )

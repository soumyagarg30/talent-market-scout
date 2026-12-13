def confidence_for(n: int, ratio: float) -> str:
    return "High" if n >= 30 and ratio >= 0.4 else "Medium" if n >= 10 else "Low"


def hiring_outlook(stats: dict) -> tuple:
    """Describe competing demand within the sample. Pay coverage is not scarcity."""
    n = stats["n"]
    named = stats["counts"]["Employers"]
    dated = stats["dated"]
    recent = stats["recent"]
    employers = stats["employers"]
    top = sum(list(stats["companies"].values())[:3])
    breadth = employers / max(1, named)
    freshness = recent / max(1, dated)
    concentration = top / max(1, named)
    coverage = min(named, dated) / max(n, 1)
    signals = dict(
        postings=n,
        employers=employers,
        named=named,
        dated=dated,
        recent=recent,
        top_three=top,
        pay_samples=stats["pay"]["n"],
        breadth=breadth,
        freshness=freshness,
        concentration=concentration,
    )
    thin = n < 10 or coverage < 0.6
    signals["sufficient"] = not thin
    if not n:
        rating = None
        reason = "No relevant postings were verified."
    elif thin:
        rating = "Competitive"
        reason = f"Planning assumption only: evidence is limited (matching ads {n}, named {named}, dated {dated})."
    elif freshness >= 0.4 and breadth >= 0.5 and concentration <= 0.5:
        rating = "Hard to fill"
        reason = f"{recent} of {dated} dated ads appeared this week across a sample of {employers} distinct employers, signalling active competition."
    elif freshness < 0.2 and concentration >= 0.6:
        rating = "Favourable"
        reason = f"Only {recent} of {dated} dated ads are recent and three employers account for {top} of {named} named ads, suggesting less visible competition."
    else:
        rating = "Competitive"
        reason = f"{employers} employers advertised similar roles and {recent} of {dated} dated listings appeared in the past week."
    signals["reason"] = reason.replace("this week", "in the past seven days")
    signals["confidence"] = (
        "Low" if thin else confidence_for(min(dated, named), coverage)
    )
    if stats.get("single_page") and signals["confidence"] == "High":
        signals["confidence"] = "Medium"
    return rating, signals

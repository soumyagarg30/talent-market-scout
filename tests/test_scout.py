import httpx
import pytest
from langchain_core.messages import AIMessage
from langgraph.types import Command
from tenacity import wait_none

from src import graph, llm
from src.analysis.confidence import confidence_for
from src.analysis.pay import normalise_to_annual, pay_stats
from src.analysis.skills import count_skills
from src.nodes import analysis, report, search
from src.schemas import (
    IndexedBatch,
    ClarityCheck,
    HiringRequest,
    PostingAnalysis,
    SearchPlan,
)
from src.tools import adzuna


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    class Offline:
        def with_structured_output(self, *a, **kw):
            return self

        def bind_tools(self, *a):
            return self

        def invoke(self, *a):
            return AIMessage(content="")

    monkeypatch.setattr(llm, "get_llm", Offline)
    monkeypatch.setattr(llm, "get_fallback_llm", Offline)
    monkeypatch.setattr(search, "get_llm", Offline)


def begin(role="Data Analyst", place="Bangalore", approval=False):
    g = graph.build(approval)
    state, cfg = graph.start(HiringRequest(role=role, location=place))
    return g, cfg, g.invoke(state, cfg)


@pytest.mark.parametrize(
    "role,place",
    [
        ("Nurse", "Delhi"),
        ("Rust Developer", "Tulsa"),
        ("CEO", "Mumbai"),
        ("Data Analyst", "Bangalore"),
    ],
)
def test_clear(role, place):
    result = begin(role, place)[2]
    assert result["stats"]["n"] == 0


@pytest.mark.parametrize(
    "role,place,answers",
    [("Engineer", "Texas", ["", "idk"]), ("xyz", "abc", ["idk", ""])],
)
def test_unclear(role, place, answers):
    g, cfg, r = begin(role, place)
    for _ in range(2):
        assert r["__interrupt__"]
        r = g.invoke(Command(resume=answers), cfg)
    assert any("Assumed" in x for x in r["run_notes"])


def test_pause():
    g, cfg, r = begin("Engineer", "Texas", True)
    r = g.invoke(Command(resume=["Software Engineer", "Austin"]), cfg)
    assert r["__interrupt__"][0].value["plan"]["location"] == "Austin"
    assert g.invoke(Command(resume="approve"), cfg)["search_plan"].country_code == "us"


def test_missing_tool_call_stops_without_broadening(monkeypatch):
    r = begin()[2]
    assert r["retry_count"] == 0 and r["halt_search"] and r["errors"]
    assert r["brief"].outlook is None and r["brief"].status == "insufficient_data"
    assert "Pay data unavailable" in r["brief"].insights[1].statement


def test_batches():
    rows = [
        dict(id=str(i), title="A", company="ABC", description="SQL SQL")
        for i in range(551)
    ]
    s = dict(
        postings=rows,
        request=None,
        target={},
        search_plan=SearchPlan(
            title_variants=["A", "B"], location="Delhi", country_code="in"
        ),
    )
    batches = analysis.dispatch_batches(s)
    assert len(batches) == 125
    s["batch_results"] = [
        dict(id=r["id"], relevant=True, skills=["SQL"])
        for b in batches
        for r in b.arg["batch"]
    ]
    assert analysis.merge_analysis(s)["stats"]["skills"] == {"SQL": 500}


def test_numbers():
    assert pay_stats([])["median"] is None
    assert pay_stats([{}, dict(salary_min=10, salary_is_predicted=True)])["n"] == 0
    assert normalise_to_annual(10, 20, "hourly") == 31200
    assert normalise_to_annual(None, 100, "monthly") == 1200
    assert pay_stats([dict(salary_min=1)])["p75"] == 1
    assert pay_stats([dict(salary_min=i) for i in [1, 2, 3, 4, 100]])["n"] == 4
    assert count_skills([["postgres", "PSQL", "js"], ["PostgreSQL"]]) == {
        "PostgreSQL": 2,
        "JavaScript": 1,
    }
    assert [confidence_for(n, 0.4) for n in [0, 10, 30]] == ["Low", "Medium", "High"]
    r = begin()[2]
    r["brief"].insights[0].statement = "99999 postings"
    with pytest.raises(ValueError):
        report.validate_numbers(r["brief"], r["stats"])


@pytest.mark.parametrize("status", [429, 503, None])
def test_backoff(status, monkeypatch):
    calls = []

    def get(*args, **kwargs):
        calls.append(1)
        if not status:
            raise httpx.TimeoutException("timeout")
        return httpx.Response(status)

    monkeypatch.setattr(adzuna.httpx, "get", get)
    monkeypatch.setattr(adzuna.fetch.retry, "wait", wait_none())
    for k in ["ADZUNA_APP_ID", "ADZUNA_APP_KEY"]:
        monkeypatch.setenv(k, "test")
    assert adzuna.search_jobs.invoke(dict(what="x", where="y"))["error"]
    assert len(calls) == (1 if status in (429, 503) else 2)


def test_malformed(monkeypatch):
    class Mock:
        def with_structured_output(self, *args, **kwargs):
            return self

        def invoke(self, prompt):
            return None

    monkeypatch.setattr(llm, "get_llm", Mock)
    monkeypatch.setattr(llm, "get_fallback_llm", Mock)
    notes = []
    assert llm.structured(ClarityCheck, "", notes) is None and len(notes) == 3


def test_live_path_mocked(monkeypatch):
    class Model:
        def bind_tools(self, tools):
            return self

        def invoke(self, history):
            return AIMessage(
                content="",
                tool_calls=[
                    dict(
                        name="search_jobs",
                        args=dict(what="analyst", where="Delhi"),
                        id="job",
                    )
                ],
            )

        def with_structured_output(self, schema, **kwargs):
            class Output:
                def invoke(self, prompt):
                    if schema == ClarityCheck:
                        return schema(is_clear=True, questions=[])
                    if schema == SearchPlan:
                        return schema(
                            title_variants=["Analyst", "Data Analyst"],
                            location="Delhi",
                            country_code="zz",
                        )
                    if issubclass(schema, IndexedBatch):
                        return schema(
                            listing_1=dict(
                                relevant=True, skills=["SQL"], seniority="mid"
                            )
                        )
                    return None

            return Output()

    monkeypatch.setattr(search, "get_llm", Model)
    monkeypatch.setattr(llm, "get_llm", Model)
    rows = [dict(id=i, title="Analyst", company={"display_name": "A"}) for i in "aab"]
    responses = iter([rows] + [[]] * 12)

    def fetch(*args):
        result = next(responses)
        if not result:
            raise httpx.TimeoutException("timeout")
        return result

    monkeypatch.setattr(adzuna, "fetch", fetch)
    for k in ["ADZUNA_APP_ID", "ADZUNA_APP_KEY"]:
        monkeypatch.setenv(k, "test")
    state, cfg = graph.start(HiringRequest(role="Data Analyst", location="Delhi"))
    r = graph.build(False).invoke(state, cfg)
    assert (
        r["errors"]
        and r["stats"]["n"] == 1
        and r["retry_count"] == 1
        and r["halt_search"]
    )
    assert r["search_plan"].country_code == "in"
    assert "deterministic" in " ".join(r["run_notes"])


def test_cap_includes_retries(monkeypatch):
    from src.tools import budget

    for _ in range(24):
        budget.remaining(reserve=True)
    calls = []

    def timeout(*args, **kwargs):
        calls.append(1)
        raise httpx.TimeoutException("timeout")

    monkeypatch.setattr(adzuna.httpx, "get", timeout)
    monkeypatch.setattr(adzuna.fetch.retry, "wait", wait_none())
    with pytest.raises(budget.BudgetExhausted):
        adzuna.fetch("unused", {})
    assert len(calls) == 1 and budget.remaining() == 0


@pytest.mark.parametrize(
    "n,recent,employers,top,expected",
    [
        (9, 8, 8, 4, "Competitive"),
        (40, 25, 30, 8, "Hard to fill"),
        (40, 4, 6, 30, "Favourable"),
        (40, 12, 25, 10, "Competitive"),
    ],
)
def test_outlook(n, recent, employers, top, expected):
    from src.analysis.confidence import hiring_outlook

    stats = dict(
        n=n,
        counts={"Employers": n},
        dated=n,
        recent=recent,
        employers=employers,
        companies={"a": top - 2, "b": 1, "c": 1},
        pay={"n": 0},
    )
    assert hiring_outlook(stats)[0] == expected
    stats["pay"]["n"] = n
    assert hiring_outlook(stats)[0] == expected
    stats["dated"] = 0
    assert hiring_outlook(stats)[0] == "Competitive"

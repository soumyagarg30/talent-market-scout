"""Regression coverage for assessment audit findings, with no external requests."""

import json
from pathlib import Path
from unittest.mock import Mock
import pytest
from langchain_core.messages import AIMessage
from langgraph.types import Command
from pydantic import ValidationError
from src import graph, ask
from src.analysis.pay import pay_stats
from src.nodes import search, analysis, intake, report
from src.tools import adzuna
from src.schemas import HiringRequest, HiringOutlook, Brief


@pytest.fixture
def offline(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ADZUNA_APP_ID", "test")
    monkeypatch.setenv("ADZUNA_APP_KEY", "test")
    for module in (search, intake, analysis, report):
        monkeypatch.setattr(module, "structured", lambda *args, **kw: None)
    model = Mock()
    model.bind_tools.return_value = model
    model.invoke.return_value = AIMessage(
        content="",
        tool_calls=[
            dict(
                name="search_jobs",
                id="call",
                args=dict(what="Data Analyst", where="Bangalore", country="in"),
            )
        ],
    )
    monkeypatch.setattr(search, "get_llm", lambda: model)
    fetch = Mock(return_value=[])
    monkeypatch.setattr(adzuna, "fetch", fetch)
    return model, fetch


def approved(single=True):
    g = graph.build(True)
    state, cfg = graph.start(HiringRequest(role="Data Analyst", location="Bangalore"))
    pause = g.invoke(state, cfg)["__interrupt__"][0].value
    plan = dict(pause["plan"], target_n=20, single_page=single)
    return g.invoke(Command(resume=plan), cfg)


def row(i, match=True):
    return dict(
        id=str(i),
        title="Data Analyst" if match else "Cook",
        company={"display_name": str(i)},
        description="SQL",
        salary_is_predicted=0,
    )


@pytest.mark.parametrize("single", [True, False])
def test_relevant_coverage_retries_even_at_raw_target(offline, single):
    model, fetch = offline
    fetch.side_effect = [
        [row(i, i == 0) for i in range(20)],
        [row(0), row(21)],
        [row(i) for i in range(21, 36)],
    ]
    r = approved(single)
    model.bind_tools.assert_called_with([adzuna.search_jobs])
    assert [c.args[1]["max_days_old"] for c in fetch.call_args_list] == [30, 60, 90]
    assert r["retry_count"] == 2 and r["coverage_ok"]
    assert r["stats"]["n"] == 16 and r["stats"]["analysed"] == 35
    assert len({i["id"] for i in r["batch_results"]}) == 35
    assert r["stats"]["skills"]["SQL"] == 16


def test_empty_and_exhaustion(offline):
    r = approved()
    assert r["retry_count"] == 2 and r["brief"].outlook is None
    assert r["brief"].status == "insufficient_data"
    assert any("Limited coverage" in note for note in r["brief"].run_notes.notes)
    assert (Path("outputs") / r["run_id"] / "brief.md").exists()


def test_one_attempt_with_enough_evidence(offline):
    model, fetch = offline
    fetch.return_value = [row(i) for i in range(20)]
    r = approved()
    assert r["retry_count"] == 0 and model.invoke.call_count == 1
    b = r["brief"]
    report.validate_numbers(b, r["stats"])
    wrong = b.model_copy(deep=True)
    wrong.summary = "There were 20 roles. The median pay was USD 20."
    with pytest.raises(ValueError):
        report.validate_numbers(wrong, r["stats"])
    wrong = b.model_copy(deep=True)
    wrong.insights[1].statement = "Median pay 20."
    with pytest.raises(ValueError):
        report.validate_numbers(wrong, r["stats"])
    with pytest.raises(ValidationError):
        Brief.model_validate(dict(b.model_dump(), summary="Only one sentence."))
    with pytest.raises(ValidationError):
        HiringOutlook(rating="Inconclusive", reason="Unknown", confidence="Low")
    with pytest.raises(ValidationError):
        HiringOutlook(rating="Competitive", reason="first\nsecond", confidence="Low")


@pytest.mark.parametrize(
    "period,value,annual",
    [
        ("hourly", 25, 52000),
        ("month", 4000, 48000),
        ("annual", 60000, 60000),
        ("fortnight", 500, None),
    ],
)
def test_units_at_ingestion(period, value, annual):
    source = dict(
        row(1), salary_min=value, salary_max=value, period=period, currency="USD"
    )
    assert pay_stats([adzuna.normalise(source, "us")])["median"] == annual
    assert pay_stats([adzuna.normalise(source, "in")])["n"] == 0
    assert (
        pay_stats([adzuna.normalise(dict(source, salary_period="daily"), "us")])["n"]
        == 0
    )


def test_corrected_answer_replaces_old_uncertainty(offline):
    g = graph.build(True)
    state, cfg = graph.start(HiringRequest(role="Engineer", location="Texas"))
    g.invoke(state, cfg)
    g.invoke(Command(resume=["idk", "Austin"]), cfg)
    r = g.invoke(Command(resume=["Software Engineer"]), cfg)
    assert r["target"] == {"role": "Software Engineer", "location": "Austin"}
    assert not any("Assumed original scope" in note for note in r["run_notes"])


def test_market_fallback_and_ambiguity(offline):
    assert (
        search.plan_search(
            dict(request=HiringRequest(role="Data Analyst", location="London, UK"))
        )["search_plan"].country_code
        == "gb"
    )
    assert (
        len(
            intake.intake(
                dict(
                    request=HiringRequest(role="Senior Engineer", location="California")
                )
            )["clarifying_questions"]
        )
        == 2
    )
    assert (
        "Engineer"
        not in intake.intake(
            dict(request=HiringRequest(role="Manager", location="Austin"))
        )["clarifying_questions"][0]
    )
    g = graph.build(False)
    r = g.invoke(
        *graph.start(HiringRequest(role="Data Analyst", location="Tokyo, Japan"))
    )
    assert r["__interrupt__"][0].value["plan"]["country_code"] == "zz"
    assert not offline[1].called


@pytest.mark.parametrize("city", ["bangalore", "austin"])
def test_refuse_unknown_scope(city):
    d = json.loads((Path("samples") / city / "explorer.json").read_text())
    for q in (
        "What is the median salary for COBOL engineers?",
        "How many ads mention SQL and COBOL?",
        "Which companies use COBOL?",
    ):
        result = ask.answer(q, d)
        assert not result["ids"] and "cobol" in result["text"].lower()
    assert len(ask.answer("What is the median salary?", d)["ids"]) == 6


def test_explain_filters():
    d = json.loads(Path("samples/austin/explorer.json").read_text())
    result = ask.answer("Which employers mention C++ and Python?", d)
    assert result["filters"] == ["Skills: C++, Python"]
    assert len(result["ids"]) == 4
    assert not ask.answer("Median pay for remote and hybrid jobs", d)["ids"]
    assert ask.answer("Which locations are hiring?", d)["ids"]


def test_rejected_exact_title(monkeypatch):
    from src.schemas import BatchAnalysis

    response = BatchAnalysis(
        items=[dict(id="1", relevant=False, skills=[], seniority="unknown")]
    )
    monkeypatch.setattr(analysis, "structured", lambda *args: response)
    req = HiringRequest(role="Data Analyst", location="Bangalore")
    result = analysis.analyse_batch(
        dict(
            request=req,
            target=dict(role=req.role, location=req.location),
            batch=[dict(row(1), description="An online training course")],
        )
    )
    assert not result["batch_results"][0]["relevant"]
    assert "Review listing 1" in result["run_notes"][0]


def test_multiple_workers(offline, monkeypatch):
    monkeypatch.setenv("SCOUT_WORKERS", "2")
    assert (
        graph.start(HiringRequest(role="Data Analyst", location="Bangalore"))[1][
            "max_concurrency"
        ]
        == 2
    )
    offline[1].return_value = [row(i) for i in range(20)]
    result = approved()
    assert result["stats"]["n"] == 20 and result["stats"]["skills"]["SQL"] == 20


@pytest.mark.parametrize(
    "title,description,expected",
    [
        ("Data Analyst", "About us. We build software.", True),
        ("Sr. Data Analyst", "We are hiring a Sr. Data Analyst.", True),
        (" senior  DATA Analyst ", "", True),
        ("Data Analyst", "Job Title: Data Analyst Location: Bengaluru", True),
        (
            "Data Analyst",
            "We are looking for a motivated entry-level data analyst.",
            True,
        ),
        (
            "Data Analyst",
            "Job title: Sales Manager with Data Analyst experience",
            False,
        ),
        ("Data Analyst", "We are hiring a cook to work with our data analyst.", False),
        ("Data Analyst", "An online training course", False),
        ("Data Analyst", "Help train AI models.", False),
        ("Data Analyst Recruiter", "", False),
        ("Data Analyst Trainer", "", False),
        ("Junior Data Analyst Intern", "", False),
    ],
)
def test_title_resolution(title, description, expected):
    item = dict(relevant=False, method="Ollama + literal", skills=[])
    posting = dict(row(1), title=title, description=description)
    for _ in range(2):
        analysis.verify_item(item, posting, "Data Analyst")
        assert item["relevant"] is expected
        assert item["extractor_relevant"] is False


@pytest.mark.parametrize("method", ["literal", "Ollama + literal"])
def test_contradiction_overrides_title(method):
    item = dict(relevant=True, method=method, skills=[])
    analysis.verify_item(
        item, dict(row(1), description="Job Title: Accountant"), "Data Analyst"
    )
    assert not item["relevant"]


def test_title_matches_count_towards_coverage(offline, monkeypatch):
    from src.schemas import BatchAnalysis

    def reject(schema, prompt, notes, check):
        import re

        ids = re.findall(r'"id": "(\d+)"', prompt)
        result = BatchAnalysis(
            items=[
                dict(id=i, relevant=False, skills=[], seniority="unknown") for i in ids
            ]
        )
        check(result)
        return result

    monkeypatch.setattr(analysis, "structured", reject)
    offline[1].return_value = [row(i) for i in range(16)]
    result = approved()
    assert result["coverage_ok"] and result["retry_count"] == 0
    assert result["stats"]["title_rescues"] == 16
    assert "model disagreement" in result["brief"].summary


def test_outage_stops_before_broadening(offline):
    from src import progress

    offline[1].side_effect = adzuna.Unavailable(503)
    status = {}
    token = progress.observer.set(status)
    try:
        r = approved()
    finally:
        progress.observer.reset(token)
    assert offline[1].call_count == 1 and r["retry_count"] == 0
    assert "503" in status["warning"] and r["halt_search"]


def test_country_search_omits_city_filter(offline):
    for where in ("India", "Bangalore"):
        adzuna.search_jobs.invoke(
            dict(what="Data Scientist", where=where, country="in")
        )
    first, second = offline[1].call_args_list
    assert "where" not in first.args[1]
    assert second.args[1]["where"] == "Bangalore"


def test_identical_batch_reuses_only_validated_results(offline, monkeypatch):
    from src.schemas import BatchAnalysis

    req = HiringRequest(role="Data Analyst", location="Bangalore")
    state = dict(
        request=req, target=dict(role=req.role, location=req.location), batch=[row(1)]
    )
    response = BatchAnalysis(
        items=[dict(id="1", relevant=True, skills=["SQL"], seniority="unknown")]
    )
    model = Mock(side_effect=[None, response, response])
    monkeypatch.setattr(analysis, "structured", model)
    for expected in ("literal", "Ollama + literal", "Ollama + literal (cached)"):
        assert analysis.analyse_batch(state)["batch_results"][0]["method"] == expected
    state["batch"][0]["description"] = "SQL and Python"
    assert (
        analysis.analyse_batch(state)["batch_results"][0]["method"]
        == "Ollama + literal"
    )
    assert model.call_count == 3


def test_nationwide_plan_retains_approved_scope(monkeypatch):
    from src.schemas import SearchPlan

    plan = SearchPlan(
        title_variants=["Data Scientist", "Senior Data Scientist"],
        location="India",
        country_code="in",
    )
    monkeypatch.setattr(
        search,
        "structured",
        lambda *a: plan.model_copy(
            update={"location": "India, Mumbai, Delhi, Bengaluru"}
        ),
    )
    state = dict(
        request=HiringRequest(role="Data Scientist", location="India"),
        search_plan=plan,
        retry_count=0,
        stats={"n": 0},
    )
    assert search.broaden_search(state)["search_plan"].location == "India"


def test_inference_timeout_does_not_repeat(monkeypatch):
    from src import llm
    from src.schemas import SearchPlan
    import httpx

    client = Mock()
    client.with_structured_output.return_value.invoke.side_effect = httpx.ReadTimeout(
        "timeout"
    )
    monkeypatch.setattr(llm, "get_llm", lambda: client)
    monkeypatch.setattr(llm, "get_fallback_llm", lambda: client)
    assert llm.structured(SearchPlan, "", []) is None
    assert client.num_predict == 320
    assert client.with_structured_output.call_count == 1


def test_stalled_stream_releases_queue_and_recovers(monkeypatch):
    import httpx
    from threading import Event
    from src import inference, progress
    from time import monotonic

    release = Event()
    run = {}
    token = progress.observer.set(run)
    started = monotonic()
    try:
        with pytest.raises(httpx.ReadTimeout):
            inference.bounded(lambda: release.wait(5), 0.03)
        assert monotonic() - started < 2
        assert run["model_unavailable"] and inference.retry_after() > 0
        with pytest.raises(httpx.ReadTimeout):
            inference.bounded(lambda: pytest.fail("should skip"), 1)
    finally:
        release.set()
        progress.observer.reset(token)
    monkeypatch.setattr(inference, "monotonic", lambda: started + 60)
    assert inference.bounded(lambda: "ready", 1) == "ready"


def test_stalled_search_does_not_spend_quota(offline):
    import httpx

    model, fetch = offline
    model.invoke.side_effect = httpx.ReadTimeout("timeout")
    result = approved()
    assert result["halt_search"] and not result["retry_count"]
    assert "Ollama" in result["errors"][0]
    fetch.assert_not_called()


def test_skip_only_redundant_intake(monkeypatch):
    check = Mock(return_value=None)
    monkeypatch.setattr(intake, "structured", check)

    def questions(role, location):
        return intake.intake(dict(request=HiringRequest(role=role, location=location)))[
            "clarifying_questions"
        ]

    assert not questions("Data Scientist", "India")
    assert len(questions("Engineer", "Texas")) == 2
    check.assert_not_called()
    questions("Nurse", "Delhi")
    questions("Data Scientist", "Unlisted Town")
    assert check.call_count == 2


def test_cached_plan_still_pauses_for_approval(offline, monkeypatch):
    from src.schemas import SearchPlan

    planner = Mock(
        return_value=SearchPlan(
            title_variants=["Data Scientist", "Senior Data Scientist"],
            location="India",
            country_code="in",
        )
    )
    monkeypatch.setattr(search, "structured", planner)
    for mode in ["Hybrid", "Hybrid", "Remote"]:
        request = HiringRequest(role="Data Scientist", location="India", work_mode=mode)
        result = graph.build(True).invoke(*graph.start(request))
        assert result["__interrupt__"][0].value["plan"]["location"] == "India"
    assert planner.call_count == 2
    offline[1].assert_not_called()


def test_reordered_partial_cache_preserves_provider_ids(offline, monkeypatch):
    from src.schemas import BatchAnalysis

    req = HiringRequest(role="Data Scientist", location="India")
    calls = []

    def vote(schema, prompt, notes, check):
        entries = json.JSONDecoder().raw_decode(prompt.split("Postings:\n")[1])[0]
        calls.append([r["id"] for r in entries])
        result = BatchAnalysis(
            items=[
                dict(
                    id=r["id"],
                    relevant=r["title"] == "Scientist",
                    skills=[],
                    seniority="mid",
                )
                for r in entries
            ]
        )
        check(result)
        return result

    monkeypatch.setattr(analysis, "structured", vote)
    a, b, c = [
        dict(row(i), title=t)
        for i, t in zip(
            [5999307430, 5999307431, 5999307432], ["Scientist", "Cook", "Cook"]
        )
    ]

    def run(rows):
        return analysis.analyse_batch(
            dict(
                batch=rows,
                request=req,
                target=dict(role=req.role, location=req.location),
            )
        )["batch_results"]

    run([a, b])
    results = run([b, c, a])
    assert [(i["id"], i["relevant"]) for i in results] == [
        (b["id"], False),
        (c["id"], False),
        (a["id"], True),
    ]
    assert calls == [["1", "2"], ["1"]]
    monkeypatch.setenv("LLM_MODEL", "different")
    run([a, b])
    assert len(calls) == 3


def test_inference_requires_one_output_for_every_listing():
    from src.schemas import indexed_schema

    facts = dict(relevant=True, skills=["SQL"], seniority="mid")
    schema = indexed_schema(2)
    with pytest.raises(ValidationError):
        schema(listing_1=facts)
    with pytest.raises(ValidationError):
        schema(listing_1=facts, listing_2=facts, listing_3=facts)
    result = schema(listing_2=dict(facts, relevant=False), listing_1=facts)
    assert [(r.id, r.relevant) for r in result.items] == [("1", True), ("2", False)]


@pytest.mark.parametrize(
    "description,expected",
    [
        ("We are seeking a quality engineer for our AI group.", False),
        ("We are seeking a specialist in predictive modeling.", True),
    ],
)
def test_data_scientist_adjacent_role(description, expected):
    item = dict(method="Ollama + literal", relevant=True, skills=[])
    analysis.verify_item(
        item,
        dict(row(1), title="Specialist, Software Engineering", description=description),
        "Data Scientist",
    )
    assert item["relevant"] is expected

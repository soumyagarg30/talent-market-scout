from pathlib import Path
import json
from statistics import median
import httpx
import pytest
from starlette.testclient import TestClient
from starlette.applications import Starlette
from concurrent.futures import ThreadPoolExecutor
from src import ask, explorer, explorer_api
from src.tools.budget import remaining


@pytest.fixture(params=["bangalore", "austin"])
def evidence(request):
    return json.loads((Path("samples") / request.param / "explorer.json").read_text())


def test_reconcile(evidence):
    rows = evidence["rows"]
    assert len({r["id"] for r in rows}) == len(rows)
    assert median(r["pay"] for r in rows if r["pay"]) == evidence["pay"]["median"]
    for skill, count in evidence["skills"].items():
        ids = {r["id"] for r in rows if skill in r["skills"]}
        assert len(ids) == count
    for link in evidence["links"]:
        a, b = (
            {r["id"] for r in rows if k in r["skills"]} for k in (link["a"], link["b"])
        )
        assert len(a & b) == link["count"]
        assert len(a & b) / len(a | b) == pytest.approx(link["jaccard"])


def test_exact_citations(evidence):
    a, b = evidence["links"][0]["a"], evidence["links"][0]["b"]
    expected = {r["id"] for r in evidence["rows"] if {a, b} <= set(r["skills"])}
    result = ask.answer(f"How many listings mention {a} and {b}?", evidence)
    assert set(result["ids"]) == expected
    follow = ask.answer("Which employers are hiring?", evidence, result["ids"])
    assert set(follow["ids"]) == expected
    assert not ask.answer("What is the pay?", evidence, [])["ids"]
    salary = ask.answer("What is the median salary?", evidence)
    assert len(salary["ids"]) == evidence["pay"]["n"]
    assert f"{evidence['pay']['median']:,.0f}" in salary["text"]
    assert not ask.answer("How many applicants were hired?", evidence)["ids"]


def test_jd(evidence):
    jd = "Data Analyst\nWe need a young and energetic rockstar. PostgreSQL, psql, JavaScript, C++, PowerBI"
    result = explorer.review(jd, evidence)
    assert result["found"] == ["C++", "JavaScript", "PostgreSQL", "Power BI"]
    assert "rockstar" not in result["revised"]
    assert not result["pay"] and "[confirm" in result["revised"]
    x = explorer.review(
        "Software Engineer\nHybrid. Pay $120,000. Responsibilities include Java and C#.",
        evidence,
    )
    assert x["mode"] == "Hybrid" and x["pay"]
    assert x["found"] == ["C#", "Java"]


def test_offline_quotes(evidence, monkeypatch):
    def offline(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx, "post", offline)
    r = evidence["rows"][0]
    question = "What is described about " + r["description"].split()[3] + "?"
    result = ask.answer(question, evidence)
    for quote in result["quotes"]:
        assert (
            quote["text"]
            in next(i for i in evidence["rows"] if i["id"] == quote["id"])[
                "description"
            ]
        )


def test_explorer_api(evidence):
    before = remaining()
    with ThreadPoolExecutor(1) as worker:
        client = TestClient(Starlette(routes=explorer_api.routes({}, worker)))
        url = "/api/explore/" + evidence["id"]
        assert client.get(url).json() == evidence
        assert client.get(url + "/brief").is_success
        assert client.post(url + "/review", json={"text": "  "}).status_code == 400
        assert client.post(
            url + "/review", json={"text": "Software Engineer. AWS"}
        ).is_success
        assert (
            client.post(
                url + "/ask", json={"text": "median salary", "scope": ["other"]}
            ).status_code
            == 400
        )
        assert client.post(url + "/ask", json={"text": "median salary"}).is_success
        assert (
            client.post(
                url + "/ask",
                json={"text": "median salary"},
                headers={"Sec-Fetch-Site": "cross-site"},
            ).status_code
            == 403
        )
        assert client.get("/api/explore/missing").status_code == 404
    assert remaining() == before

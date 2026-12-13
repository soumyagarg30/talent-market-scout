from starlette.testclient import TestClient
import app


def test_browser_api(monkeypatch):
    client = TestClient(app.app)
    assert "Where are you hiring" in client.get("/").text
    assert client.get("/.env").status_code == 404
    assert (
        client.post("/api/runs", json={"role": "", "location": ""}).status_code == 400
    )
    monkeypatch.setattr(app.queue, "submit", lambda *args: None)
    response = client.post(
        "/api/runs", json={"role": "Data Analyst", "location": "Bangalore"}
    )
    uid = response.json()["id"]
    url = "/api/runs/" + uid
    assert client.get(url).json()["phase"] == "queued"
    assert client.get(url + "/brief.json").status_code == 404
    app.runs[uid].update(phase="paused", pause={"plan": {}})
    monkeypatch.setattr(app, "refresh", lambda: ["ADZUNA_APP_ID"])
    assert client.post(url + "/resume", json={}).status_code == 400
    monkeypatch.setattr(app, "refresh", lambda: [])
    assert client.post(
        url + "/resume",
        json={
            "title_variants": ["Data Analyst", "BI Analyst"],
            "location": "Bangalore",
            "country_code": "in",
        },
    ).is_success
    assert client.post(url + "/resume", json={}).status_code == 409
    app.runs.pop(uid)


def test_persistent_preferences_and_pause(tmp_path, monkeypatch):
    from src import storage
    from src.nodes import intake, analysis, search, report
    from src.graph import build
    from src.tools import adzuna
    from datetime import datetime, UTC

    from langchain_core.messages import AIMessage

    class Bound:
        def bind_tools(self, tools):
            return self

        def invoke(self, history):
            return AIMessage(
                content="",
                tool_calls=[
                    dict(
                        name="search_jobs",
                        id="a",
                        args=dict(
                            what="Software Engineer", where="Austin", country="us"
                        ),
                    )
                ],
            )

    monkeypatch.setattr(search, "get_llm", Bound)
    monkeypatch.chdir(tmp_path)
    for module in (intake, analysis, search, report):
        monkeypatch.setattr(module, "structured", lambda *a, **kw: None)
    monkeypatch.setattr(app, "refresh", lambda: [])
    monkeypatch.setattr(app, "runs", {})
    monkeypatch.setattr(app.queue, "submit", lambda fn, *args: fn(*args))
    monkeypatch.setenv("ADZUNA_APP_ID", "test")
    monkeypatch.setenv("ADZUNA_APP_KEY", "test")
    calls = []

    def page(*a):
        calls.append(1)
        return [
            dict(
                id="123",
                title="Software Engineer",
                company={"display_name": "Test"},
                description="Python",
                created=datetime.now(UTC).isoformat(),
            )
        ]

    monkeypatch.setattr(adzuna, "fetch", page)

    def restart():
        monkeypatch.setattr(app, "runs", storage.history())
        monkeypatch.setattr(app, "graph", build(True, tmp_path / "checkpoints.sqlite3"))

    restart()
    client = TestClient(app.app)
    req = dict(
        role="Engineer",
        location="Texas",
        remember=True,
        currency="USD",
        work_mode="Hybrid",
    )
    uid = client.post("/api/runs", json=req).json()["id"]
    url = "/api/runs/" + uid
    restart()
    assert client.get(url).json()["pause"]["questions"]
    assert client.post(url + "/resume", json=["Software Engineer", "Austin"]).is_success
    restart()
    plan = client.get(url).json()["pause"]["plan"]
    plan["single_page"] = True
    plan["target_n"] = 1
    assert client.post(url + "/resume", json=plan).is_success
    restart()
    assert client.get(url).json()["phase"] == "done"
    assert client.get(url + "/brief.json").json()["outlook"]["rating"] == "Competitive"
    prefs = client.get("/api/preferences").json()
    assert prefs["country"] == "us" and prefs["work_mode"] == "Hybrid"
    second = client.post(
        "/api/runs", json=dict(role="Software Engineer", apply_memory=True, **prefs)
    ).json()["id"]
    assert any("saved preferences" in n for n in app.runs[second]["notes"])
    client.post("/api/runs/" + second + "/resume", json=plan)
    assert len(calls) == 1
    assert client.post("/api/preferences", json={}).json() == {}
    assert client.get(url).json()["phase"] == "done"


def test_memory_migration(tmp_path, monkeypatch):
    from src import storage
    from src.graph import build

    path = tmp_path / "checkpoint.db"
    monkeypatch.setattr(app, "graph", build(True, path))
    storage.put("memory", "workspace", {"country": "gb"})
    assert app.load_preferences() == {"country": "gb"}
    assert storage.get("memory", "workspace") is None
    app.save_preferences({})
    monkeypatch.setattr(app, "graph", build(True, path))
    assert app.load_preferences() == {}


def test_history_recovers_finished_run_after_restart(monkeypatch):
    from src import storage

    uid = "retiring"
    monkeypatch.setattr(app, "runs", {uid: dict(phase="interrupted")})
    storage.put("run", uid, dict(id=uid, phase="empty", found=0))
    assert TestClient(app.app).get("/api/runs/" + uid).json()["phase"] == "empty"

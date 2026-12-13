import pytest
from src.tools import budget


@pytest.fixture(autouse=True)
def separate_call_counter(tmp_path, monkeypatch):
    monkeypatch.setattr(budget, "DB", tmp_path / "budget.sqlite3")


@pytest.fixture(autouse=True)
def separate_storage(tmp_path, monkeypatch):
    from src import storage

    monkeypatch.setattr(storage, "DB", tmp_path / "storage.sqlite3")


@pytest.fixture(autouse=True)
def isolated_model_health(monkeypatch):
    from src import inference

    monkeypatch.setattr(inference, "_last_failure", 0.0)

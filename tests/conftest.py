"""No test may touch the athlete's real data: whatever a test forgets, the data folder is a temporary one."""
import pytest


@pytest.fixture(autouse=True)
def _own_data(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("COACH_DATA_DIR", str(tmp_path_factory.mktemp("data")))

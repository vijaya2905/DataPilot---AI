"""Never open a real DataPilot history database from the test suite."""
import pytest
from tempfile import TemporaryDirectory

from backend import main
from backend.history import History


@pytest.fixture(autouse=True)
def private_history(monkeypatch):
    # Short paths also work on Windows without long-path support.
    with TemporaryDirectory(prefix="dp-") as directory:
        store = History(directory)
        monkeypatch.setattr(main, "store", store)
        main.clear_sessions()
        yield store
        main.clear_sessions()

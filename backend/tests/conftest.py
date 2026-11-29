"""Fixtures shared by several test modules; puts evals/ on the path for tests that import it."""

import sys
from pathlib import Path

import pytest
from fixed_search_helpers import Searches

from music_rights_agent.rag import retriever

sys.path.insert(0, str(Path(__file__).parents[1] / "evals"))  # eval scripts are imported by tests


@pytest.fixture
def searches(monkeypatch) -> Searches:
    fake = Searches()
    monkeypatch.setattr(retriever, "search_policy", fake)
    return fake

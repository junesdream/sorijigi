"""Fixtures shared by several test modules."""

import pytest
from fixed_search_helpers import Searches

from music_rights_agent.rag import retriever


@pytest.fixture
def searches(monkeypatch) -> Searches:
    fake = Searches()
    monkeypatch.setattr(retriever, "search_policy", fake)
    return fake

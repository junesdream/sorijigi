"""verify_citations without Chroma: the chunk lookup is replaced by a dict."""

import pytest

from music_rights_agent.graph import checks
from music_rights_agent.schemas.report import Citation, Finding, Verdict

CHUNK_ID = "suno_terms::4"
CHUNK_TEXT = (
    "## Free or Basic Tier Accounts\n\nIf you are a user of the free or basic tier of the Service "
    "then you covenant and agree that you will only use such Outputs for your lawful,  \n"
    "personal and non-commercial purposes."
)
REAL_QUOTE = "you will only use such Outputs for your lawful, personal and non-commercial purposes"
INVENTED_QUOTE = "Free tier users may monetize their songs on any platform."


@pytest.fixture(autouse=True)
def fake_chunks(monkeypatch):
    store = {CHUNK_ID: CHUNK_TEXT}
    monkeypatch.setattr(
        checks, "get_chunk_texts", lambda ids: {i: store[i] for i in ids if i in store}
    )


def citation(quote: str, chunk_id: str = CHUNK_ID) -> Citation:
    return Citation(
        chunk_id=chunk_id, file="suno_terms.md", url="https://suno.com/terms", quote=quote
    )


def finding(
    *citations: Citation, verdict: Verdict = Verdict.NOT_ALLOWED, monetization: str = "not_allowed"
) -> Finding:
    return Finding(
        check="license",
        verdict=verdict,
        reasoning="r",
        monetization=monetization,
        monetization_note="m",
        citations=list(citations),
    )


def test_keeps_real_quote_despite_whitespace_differences():
    result = checks.verify_citations(finding(citation(REAL_QUOTE)))
    assert result.verdict is Verdict.NOT_ALLOWED
    assert [c.quote for c in result.citations] == [REAL_QUOTE]


def test_drops_invented_quote_but_keeps_verdict_if_one_survives():
    result = checks.verify_citations(finding(citation(REAL_QUOTE), citation(INVENTED_QUOTE)))
    assert result.verdict is Verdict.NOT_ALLOWED
    assert [c.quote for c in result.citations] == [REAL_QUOTE]


def test_unknown_chunk_id_is_dropped():
    result = checks.verify_citations(
        finding(citation(REAL_QUOTE, chunk_id="suno_terms::99"), citation(REAL_QUOTE))
    )
    assert len(result.citations) == 1
    assert result.citations[0].chunk_id == CHUNK_ID


def test_drops_quote_shorter_than_min_words():
    short = "non-commercial purposes"  # really in the chunk, but too short to count
    result = checks.verify_citations(finding(citation(short), citation(REAL_QUOTE)))
    assert [c.quote for c in result.citations] == [REAL_QUOTE]
    only_short = checks.verify_citations(finding(citation(short)))
    assert only_short.verdict is Verdict.UNCLEAR


def test_sets_unclear_when_no_citation_survives():
    result = checks.verify_citations(finding(citation(INVENTED_QUOTE)))
    assert result.verdict is Verdict.UNCLEAR
    assert result.citations == []
    assert result.reasoning.startswith("r")
    assert result.reasoning.endswith(checks.UNVERIFIED_NOTE)
    assert result.monetization == "unclear"
    assert result.monetization_note == "m" + checks.UNVERIFIED_NOTE


def test_unverified_monetization_becomes_unclear_even_if_verdict_was_unclear():
    result = checks.verify_citations(
        finding(citation(INVENTED_QUOTE), verdict=Verdict.UNCLEAR, monetization="conditional")
    )
    assert result.verdict is Verdict.UNCLEAR
    assert result.reasoning == "r"  # verdict was already unclear: no note added there
    assert result.monetization == "unclear"
    assert result.monetization_note.endswith(checks.UNVERIFIED_NOTE)


def test_verified_quote_keeps_monetization():
    result = checks.verify_citations(finding(citation(REAL_QUOTE), monetization="not_allowed"))
    assert result.monetization == "not_allowed"
    assert result.monetization_note == "m"


def test_unclear_without_citations_is_unchanged():
    original = finding(verdict=Verdict.UNCLEAR, monetization="unclear")
    assert checks.verify_citations(original) == original

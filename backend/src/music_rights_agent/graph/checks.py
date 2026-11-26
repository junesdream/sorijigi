"""Code-side validation of LLM findings. It only checks; it never decides a verdict itself."""

from music_rights_agent.rag.store import get_chunk_texts
from music_rights_agent.schemas.report import Finding, Verdict

# Shorter quotes match too easily by accident to count as evidence.
MIN_QUOTE_WORDS = 5
UNVERIFIED_NOTE = (
    " [Verdict set to unclear: none of the cited quotes could be verified in the policy text.]"
)


def _normalize(text: str) -> str:
    return " ".join(text.split())


def verify_citations(finding: Finding) -> Finding:
    """Keep only citations whose quote has at least MIN_QUOTE_WORDS words and is really
    inside the cited chunk.

    If a decided verdict loses all its citations, it becomes "unclear"."""
    if not finding.citations:
        return finding
    chunks = get_chunk_texts([c.chunk_id for c in finding.citations])
    kept = []
    for citation in finding.citations:
        quote = _normalize(citation.quote)
        chunk = chunks.get(citation.chunk_id)
        long_enough = len(quote.split()) >= MIN_QUOTE_WORDS
        if long_enough and chunk is not None and quote in _normalize(chunk):
            kept.append(citation)
    if kept or finding.verdict is Verdict.UNCLEAR:
        return finding.model_copy(update={"citations": kept})
    return finding.model_copy(
        update={
            "verdict": Verdict.UNCLEAR,
            "citations": [],
            "reasoning": finding.reasoning + UNVERIFIED_NOTE,
        }
    )

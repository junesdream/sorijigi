"""Code-side checks of LLM findings. Code may only downgrade (e.g. to unclear), never invent."""

from music_rights_agent.rag.store import get_chunk_texts
from music_rights_agent.schemas.report import Finding, Verdict

# Shorter quotes match too easily by accident to count as evidence.
MIN_QUOTE_WORDS = 5
UNVERIFIED_NOTE = (
    " [Set to unclear: none of the cited quotes could be verified in the policy text.]"
)
ACTIONS_NOTE = " [Set to allowed_with_conditions: the finding lists required actions.]"
CONDITIONS_NOTE = " [Set to conditional: the finding lists monetization conditions.]"
NO_CONDITION_NOTE = " [Set to unclear: conditional, but no condition is stated.]"


def _normalize(text: str) -> str:
    return " ".join(text.split())


def verify_citations(finding: Finding) -> Finding:
    """Keep only citations whose quote has at least MIN_QUOTE_WORDS words and is really
    inside the cited chunk.

    If a decided verdict or monetization loses all its citations, it becomes "unclear"."""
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
    if kept:
        return finding.model_copy(update={"citations": kept})
    update: dict = {"citations": [], "monetization_conditions": []}  # nothing supports them
    if finding.verdict is not Verdict.UNCLEAR:
        update |= {
            "verdict": Verdict.UNCLEAR,
            "reasoning": finding.reasoning + UNVERIFIED_NOTE,
            "original_verdict": finding.original_verdict or finding.verdict,
        }
    if finding.monetization != "unclear":
        update |= {
            "monetization": "unclear",
            "monetization_note": finding.monetization_note + UNVERIFIED_NOTE,
            "original_monetization": finding.original_monetization or finding.monetization,
        }
    return finding.model_copy(update=update)


def reconcile_verdict(finding: Finding) -> Finding:
    """Make `verdict` consistent with the required actions the model listed. It may only downgrade:
    allowed + required actions -> allowed_with_conditions. Every other combination stays (a
    not_allowed verdict may list what would have to change). The model's own verdict is kept in
    `original_verdict`."""
    if finding.verdict is not Verdict.ALLOWED or not finding.required_actions:
        return finding
    return finding.model_copy(update={
        "verdict": Verdict.ALLOWED_WITH_CONDITIONS,
        "reasoning": finding.reasoning + ACTIONS_NOTE,
        "original_verdict": finding.original_verdict or finding.verdict,
    })


def reconcile_monetization(finding: Finding) -> Finding:
    """Make `monetization` consistent with the conditions the model listed. It may only downgrade:
    allowed + conditions -> conditional; conditional without a condition -> unclear. Every other
    combination stays. The model's own value is kept in `original_monetization`."""
    conditions = bool(finding.monetization_conditions)
    if finding.monetization == "allowed" and conditions:
        value, note = "conditional", CONDITIONS_NOTE
    elif finding.monetization == "conditional" and not conditions:
        value, note = "unclear", NO_CONDITION_NOTE
    else:
        return finding
    return finding.model_copy(update={
        "monetization": value,
        "monetization_note": finding.monetization_note + note,
        "original_monetization": finding.original_monetization or finding.monetization,
    })

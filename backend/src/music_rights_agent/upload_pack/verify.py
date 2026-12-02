"""Code-side check of the model's draft. It only verifies; it never writes or decides content.

An item stays only if its source names a finished check of that platform (or the AI tool license)
and its quote is really in that check's obligations, monetization conditions or policy quotes.
A disclosure stays only with at least one verified source. Everything else is dropped and counted.
"""

from music_rights_agent.schemas.report import CheckResult
from music_rights_agent.schemas.track import Platform
from music_rights_agent.schemas.upload_pack import (
    PackSource,
    PlatformPack,
    SkippedPlatform,
    UploadPackDraft,
)

# Shorter excerpts match too easily by accident, unless they are a whole entry of the report.
MIN_QUOTE_WORDS = 3
NO_ENTRY = "the model returned no pack for this platform"
NOTHING_SOURCED = "no item or disclosure could be tied to a finding of the report"


def _normalize(text: str) -> str:
    return " ".join(text.split()).casefold()


def _texts(result: CheckResult) -> list[str]:
    return [
        _normalize(text)
        for text in (
            *result.obligations,
            *result.monetization_conditions,
            *(evidence.quote for evidence in result.evidence),
        )
    ]


def source_is_verified(
    source: PackSource, platform: Platform, usable: dict[str, CheckResult]
) -> bool:
    """A pack of a platform may rest on that platform's check or on the AI tool license check."""
    check = str(source.check)
    result = usable.get(check)
    if check not in (platform.value, "license") or result is None:
        return False
    quote = _normalize(source.quote)
    enough = len(quote.split()) >= MIN_QUOTE_WORDS
    return any(quote in text and (enough or quote == text) for text in _texts(result))


def verify_draft(
    draft: UploadPackDraft, eligible: list[Platform], usable: dict[str, CheckResult]
) -> tuple[list[PlatformPack], list[SkippedPlatform], int]:
    """The verified platform packs, the platforms left without one, and the dropped count."""
    entries = {}
    for entry in draft.platforms:  # entries for other platforms are ignored; the first one wins
        if entry.platform in eligible:
            entries.setdefault(entry.platform, entry)
    packs: list[PlatformPack] = []
    skipped: list[SkippedPlatform] = []
    removed = 0
    for platform in eligible:
        entry = entries.get(platform)
        if entry is None:
            skipped.append(SkippedPlatform(platform=platform, reason=NO_ENTRY))
            continue
        items = [i for i in entry.checklist if source_is_verified(i.source, platform, usable)]
        sources = [s for s in entry.disclosure_sources if source_is_verified(s, platform, usable)]
        disclosure = entry.ai_disclosure if sources else None
        disclosure_dropped = entry.ai_disclosure is not None and disclosure is None
        removed += len(entry.checklist) - len(items) + int(disclosure_dropped)
        if not items and disclosure is None:
            skipped.append(SkippedPlatform(platform=platform, reason=NOTHING_SOURCED))
            continue
        packs.append(PlatformPack(
            platform=platform,
            verdict=usable[platform.value].verdict,
            ai_disclosure=disclosure,
            disclosure_sources=sources if disclosure else [],
            checklist=items,
        ))
    return packs, skipped, removed

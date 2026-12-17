"""Code-side check of the model's draft. It only verifies; it never writes or decides content.

The model cites report entries by id. An id stays only if it is an entry of a finished check of
that platform or of the AI tool license check (and, for the checklist, an obligation or a
monetization condition). The pack then holds the exact text of the entry, copied from the report.
Every other id is dropped and counted. A checklist step with the same text as an earlier one is
listed once (not counted: the step is still on the list). The disclosure text is the model's own
(from the track facts) and is required for every platform.
"""

from music_rights_agent.notes import text
from music_rights_agent.schemas.report import CheckResult
from music_rights_agent.schemas.track import Language, Platform
from music_rights_agent.schemas.upload_pack import (
    EntryKind,
    PackEntry,
    PlatformPack,
    SkippedPlatform,
    UploadPackDraft,
)
from music_rights_agent.upload_pack.entries import entry_index

NO_ENTRY = text("pack_no_entry")  # English; verify_draft writes the run's language
CHECKLIST_KINDS: set[EntryKind] = {"obligation", "monetization_condition"}
ANY_KIND: set[EntryKind] = {"obligation", "monetization_condition", "evidence"}


def resolve_ids(
    ids: list[str],
    platform: Platform,
    index: dict[str, PackEntry],
    kinds: set[EntryKind],
) -> tuple[list[PackEntry], int]:
    """The entries of the cited ids (in the cited order, each once) and the dropped count.

    A platform may cite its own check and the AI tool license check; an unknown id, an id of
    another platform and an entry of the wrong kind are dropped. A repeated id is not counted."""
    kept: dict[str, PackEntry] = {}
    dropped = 0
    for entry_id in ids:
        entry = index.get(entry_id.strip())
        if entry is None or str(entry.check) not in (platform.value, "license"):
            dropped += 1
        elif entry.kind not in kinds:
            dropped += 1
        else:
            kept.setdefault(entry.id, entry)
    return list(kept.values()), dropped


def drop_repeated_texts(entries: list[PackEntry]) -> list[PackEntry]:
    """Each text once, the first entry wins. Only exact repeats (ignoring case and spacing) are
    dropped here; the model is asked to cite one id per meaning, and code does not guess
    whether two different texts mean the same."""
    seen: set[str] = set()
    kept: list[PackEntry] = []
    for entry in entries:
        key = " ".join(entry.text.casefold().split())
        if key not in seen:
            seen.add(key)
            kept.append(entry)
    return kept


def verify_draft(
    draft: UploadPackDraft, eligible: list[Platform], usable: dict[str, CheckResult],
    language: Language = Language.EN,
) -> tuple[list[PlatformPack], list[SkippedPlatform], int]:
    """The verified platform packs, the platforms left without one, and the dropped count."""
    index = entry_index(usable)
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
            skipped.append(
                SkippedPlatform(platform=platform, reason=text("pack_no_entry", language))
            )
            continue
        checklist, lost_items = resolve_ids(entry.checklist_entry_ids, platform, index,
                                            CHECKLIST_KINDS)
        checklist = drop_repeated_texts(checklist)  # not a removal: the step is still listed
        sources, lost_sources = resolve_ids(entry.disclosure_entry_ids, platform, index, ANY_KIND)
        removed += lost_items + lost_sources
        packs.append(PlatformPack(
            platform=platform,
            verdict=usable[platform.value].verdict,
            ai_disclosure=entry.ai_disclosure,
            disclosure_sources=sources,
            checklist=checklist,
        ))
    return packs, skipped, removed

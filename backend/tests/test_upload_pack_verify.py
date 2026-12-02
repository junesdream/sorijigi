"""Upload pack: platform selection, source verification and the Markdown file. No model."""

from datetime import UTC, datetime

from upload_pack_helpers import (
    CONDITION,
    LICENSE_OBLIGATION,
    OBLIGATION,
    QUOTE,
    draft_entry,
    item,
    make_report,
    result,
    source,
)

from music_rights_agent.schemas.report import Verdict
from music_rights_agent.schemas.track import Platform
from music_rights_agent.schemas.upload_pack import UploadPack, UploadPackDraft
from music_rights_agent.upload_pack import select, verify
from music_rights_agent.upload_pack.markdown import render_markdown
from music_rights_agent.upload_pack.select import split_platforms, usable_results
from music_rights_agent.upload_pack.verify import verify_draft

SPOTIFY = [Platform.SPOTIFY]


def run_verify(*entries, eligible=SPOTIFY):
    usable = usable_results(make_report())
    return verify_draft(UploadPackDraft(platforms=list(entries)), eligible, usable)


# --- which platforms get a pack ---------------------------------------------------------------


def test_only_chosen_platforms_with_a_finished_allowed_check_get_a_pack() -> None:
    eligible, skipped = split_platforms(make_report())

    assert eligible == [Platform.SPOTIFY]
    assert {s.platform: s.reason for s in skipped} == {
        Platform.APPLE_MUSIC: select.NOT_ALLOWED,
        Platform.SOUNDCLOUD: select.NOT_FINISHED,
        Platform.DEEZER: select.NOT_IN_REPORT,
    }  # youtube and the others were not chosen: not listed


def test_a_human_override_to_not_allowed_leaves_the_platform_out() -> None:
    report = make_report()
    spotify = report.checks[1].model_copy(update={"verdict": Verdict.NOT_ALLOWED})
    report = report.model_copy(update={"checks": [report.checks[0], spotify]})

    eligible, _ = split_platforms(report)

    assert eligible == []


def test_an_unclear_verdict_still_gets_a_pack() -> None:
    report = make_report()
    unclear = report.checks[1].model_copy(update={"verdict": Verdict.UNCLEAR})
    report = report.model_copy(update={"checks": [report.checks[0], unclear]})

    assert split_platforms(report)[0] == [Platform.SPOTIFY]


# --- sources are verified ---------------------------------------------------------------------


def test_verified_items_and_disclosure_are_kept_with_the_final_verdict() -> None:
    packs, skipped, removed = run_verify(draft_entry())

    assert skipped == [] and removed == 0
    assert packs[0].platform is Platform.SPOTIFY
    assert packs[0].verdict is Verdict.ALLOWED_WITH_CONDITIONS
    assert packs[0].ai_disclosure and len(packs[0].checklist) == 1


def test_a_source_may_be_an_obligation_a_condition_or_a_policy_quote() -> None:
    entry = draft_entry(checklist=[
        item("a", "spotify", OBLIGATION),
        item("b", "license", CONDITION),
        item("c", "spotify", "a specific part of a track is generated"),
        item("d", "license", LICENSE_OBLIGATION),
    ])

    packs, _, removed = run_verify(entry)

    assert [i.text for i in packs[0].checklist] == ["a", "b", "c", "d"] and removed == 0


def test_a_quote_matches_ignoring_case_and_white_space() -> None:
    entry = draft_entry(checklist=[item("a", "spotify", "label the  AI-generated\nparts")])

    packs, _, removed = run_verify(entry)

    assert len(packs[0].checklist) == 1 and removed == 0


def test_an_invented_quote_is_removed_and_counted() -> None:
    entry = draft_entry(checklist=[item(), item("b", "spotify", "Upload a lyrics file first")])

    packs, _, removed = run_verify(entry)

    assert [i.text for i in packs[0].checklist] == ["Add the AI credits."]
    assert removed == 1


def test_an_item_cannot_cite_the_check_of_another_platform() -> None:
    entry = draft_entry(checklist=[item(), item("b", "apple_music", "Use a paid plan")])

    packs, _, removed = run_verify(entry)

    assert len(packs[0].checklist) == 1 and removed == 1


def test_an_item_cannot_cite_a_check_that_did_not_finish() -> None:
    usable = usable_results(make_report())

    assert "soundcloud" not in usable
    assert not verify.source_is_verified(source("soundcloud", "Check stopped: timed out."),
                                         Platform.SOUNDCLOUD, usable)


def test_a_very_short_quote_counts_only_as_a_whole_entry() -> None:
    obligations = ("Add credits", "Add AI credits to the page")
    usable = {"spotify": result("spotify", obligations=obligations)}

    def verified(quote: str) -> bool:
        return verify.source_is_verified(source("spotify", quote), Platform.SPOTIFY, usable)

    assert verified("Add credits")  # two words, but the whole obligation
    assert not verified("Add")  # inside both entries, but too short
    assert verified("AI credits to")  # three words


def test_a_disclosure_needs_a_verified_source() -> None:
    entry = draft_entry(disclosure_sources=[source("spotify", "made up text of the policy")])

    packs, _, removed = run_verify(entry)

    assert packs[0].ai_disclosure is None and packs[0].disclosure_sources == []
    assert removed == 1
    assert len(packs[0].checklist) == 1  # the checklist stays


def test_only_the_verified_disclosure_sources_are_kept() -> None:
    sources = [source("spotify", QUOTE), source("spotify", "nope nope nope")]
    entry = draft_entry(disclosure_sources=sources)

    packs, _, _ = run_verify(entry)

    assert [s.quote for s in packs[0].disclosure_sources] == [QUOTE]


def test_a_platform_without_any_verified_content_is_listed_as_skipped() -> None:
    entry = draft_entry(
        ai_disclosure=None, disclosure_sources=[], checklist=[item("a", "spotify", "not in there")]
    )

    packs, skipped, removed = run_verify(entry)

    assert packs == [] and removed == 1
    assert [(s.platform, s.reason) for s in skipped] == [
        (Platform.SPOTIFY, verify.NOTHING_SOURCED)
    ]


def test_a_missing_entry_is_listed_and_entries_of_other_platforms_are_ignored() -> None:
    packs, skipped, removed = run_verify(draft_entry("apple_music"), eligible=SPOTIFY)

    assert packs == [] and removed == 0
    assert [(s.platform, s.reason) for s in skipped] == [(Platform.SPOTIFY, verify.NO_ENTRY)]


def test_for_a_duplicate_entry_the_first_one_wins() -> None:
    first, second = draft_entry(checklist=[item("first")]), draft_entry(checklist=[item("second")])

    packs, _, _ = run_verify(first, second)

    assert [i.text for i in packs[0].checklist] == ["first"]


# --- the Markdown file ------------------------------------------------------------------------


def test_the_markdown_has_the_disclosure_checklist_sources_and_skipped_platforms() -> None:
    report = make_report()
    packs, skipped, removed = run_verify(
        draft_entry(ai_disclosure="Line one.\n\nLine two.")
    )
    pack = UploadPack(
        run_id="r1", generated_at=datetime.now(UTC), model="m", platforms=packs,
        skipped=split_platforms(report)[1] + skipped, removed_items=removed, markdown="",
    )

    text = render_markdown(pack, report.track)

    assert text.startswith("# Upload pack: Song by Artist\n")
    assert "## Spotify" in text and "Final verdict: Allowed with conditions" in text
    assert "> Line one.\n>\n> Line two." in text
    assert "- [ ] Add the AI credits.\n  - Based on the Spotify finding: " in text
    assert f"“{OBLIGATION}”" in text
    assert "## Not included" in text and "- Apple Music: " in text
    assert text.endswith("\n") and not text.endswith("\n\n")

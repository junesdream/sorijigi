"""Upload pack: platform selection, id verification and the Markdown file. No model."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from upload_pack_helpers import (
    CONDITION,
    LICENSE_OBLIGATION,
    OBLIGATION,
    QUOTE,
    draft_entry,
    make_report,
)

from music_rights_agent.schemas.report import Verdict
from music_rights_agent.schemas.track import Platform
from music_rights_agent.schemas.upload_pack import PlatformDraft, UploadPack, UploadPackDraft
from music_rights_agent.upload_pack import select, verify
from music_rights_agent.upload_pack.entries import entry_index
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


# --- ids are verified -------------------------------------------------------------------------


def test_ids_are_built_per_check_and_kind_from_the_report() -> None:
    index = entry_index(usable_results(make_report()))

    assert index["spotify.o1"].text == OBLIGATION and index["spotify.o1"].kind == "obligation"
    assert index["spotify.e1"].text == QUOTE and index["spotify.e1"].kind == "evidence"
    assert index["license.m1"].text == CONDITION
    assert index["license.m1"].kind == "monetization_condition"
    assert index["license.o1"].text == LICENSE_OBLIGATION
    assert not any(entry_id.startswith("soundcloud") for entry_id in index)  # did not finish


def test_cited_entries_are_kept_with_their_exact_text_and_the_final_verdict() -> None:
    packs, skipped, removed = run_verify(draft_entry())

    assert skipped == [] and removed == 0
    assert packs[0].platform is Platform.SPOTIFY
    assert packs[0].verdict is Verdict.ALLOWED_WITH_CONDITIONS
    assert packs[0].ai_disclosure
    assert [(i.id, i.text) for i in packs[0].checklist] == [("spotify.o1", OBLIGATION)]
    assert [s.id for s in packs[0].disclosure_sources] == ["spotify.o1"]


def test_the_checklist_cites_obligations_and_conditions_of_platform_and_license() -> None:
    ids = ["license.o1", "spotify.o1", "license.m1"]

    packs, _, removed = run_verify(draft_entry(checklist_entry_ids=ids))

    assert [i.id for i in packs[0].checklist] == ids  # the cited order
    assert [i.text for i in packs[0].checklist] == [LICENSE_OBLIGATION, OBLIGATION, CONDITION]
    assert removed == 0


def test_a_policy_quote_is_no_checklist_step_but_may_be_a_disclosure_source() -> None:
    entry = draft_entry(
        checklist_entry_ids=["spotify.o1", "spotify.e1"], disclosure_entry_ids=["spotify.e1"]
    )

    packs, _, removed = run_verify(entry)

    assert [i.id for i in packs[0].checklist] == ["spotify.o1"] and removed == 1
    assert [s.text for s in packs[0].disclosure_sources] == [QUOTE]


def test_an_unknown_id_is_removed_and_counted() -> None:
    entry = draft_entry(checklist_entry_ids=["spotify.o1", "spotify.o9", "Upload a lyrics file"])

    packs, _, removed = run_verify(entry)

    assert [i.id for i in packs[0].checklist] == ["spotify.o1"] and removed == 2


def test_an_id_of_another_platform_is_removed() -> None:
    entry = draft_entry(
        checklist_entry_ids=["spotify.o1", "apple_music.o1"],
        disclosure_entry_ids=["apple_music.o1"],
    )

    packs, _, removed = run_verify(entry)

    assert [i.id for i in packs[0].checklist] == ["spotify.o1"]
    assert packs[0].disclosure_sources == [] and removed == 2


def test_an_id_of_a_check_that_did_not_finish_is_removed() -> None:
    entry = draft_entry(checklist_entry_ids=["spotify.o1", "soundcloud.o1"])

    packs, _, removed = run_verify(entry)

    assert [i.id for i in packs[0].checklist] == ["spotify.o1"] and removed == 1


def test_a_repeated_id_is_listed_once() -> None:
    packs, _, removed = run_verify(draft_entry(checklist_entry_ids=["spotify.o1"] * 3))

    assert [i.id for i in packs[0].checklist] == ["spotify.o1"] and removed == 0


def test_a_checklist_step_with_the_same_text_is_listed_once() -> None:
    report = make_report()
    twin = report.checks[1].model_copy(
        update={"monetization_conditions": ["  keep the PROVENANCE metadata\nintact "]}
    )
    usable = usable_results(report.model_copy(update={"checks": [report.checks[0], twin]}))
    ids = ["license.m1", "spotify.m1", "spotify.o1"]  # same meaning twice, then another step

    packs, _, removed = verify_draft(
        UploadPackDraft(platforms=[draft_entry(checklist_entry_ids=ids)]), SPOTIFY, usable
    )

    assert [i.id for i in packs[0].checklist] == ["license.m1", "spotify.o1"]  # first one wins
    assert removed == 0  # not a removed citation: the step is still on the list


def test_different_texts_are_never_merged_by_code() -> None:
    ids = ["license.o1", "license.m1", "spotify.o1"]

    packs, _, _ = run_verify(draft_entry(checklist_entry_ids=ids))

    assert len(packs[0].checklist) == 3


def test_the_prompt_asks_for_one_id_per_meaning() -> None:
    from music_rights_agent.upload_pack.prompts import PACK_SYSTEM_PROMPT

    assert "One step per meaning" in PACK_SYSTEM_PROMPT
    assert "ONE id" in PACK_SYSTEM_PROMPT


def test_the_disclosure_is_kept_without_a_source_and_the_checklist_stays() -> None:
    packs, _, removed = run_verify(draft_entry(disclosure_entry_ids=["nope.o1"]))

    assert packs[0].ai_disclosure and packs[0].disclosure_sources == []
    assert removed == 1 and len(packs[0].checklist) == 1


def test_a_disclosure_is_required_for_every_platform() -> None:
    with pytest.raises(ValidationError):
        draft_entry(ai_disclosure="   ")
    with pytest.raises(ValidationError):
        PlatformDraft(platform="spotify", checklist_entry_ids=["spotify.o1"])


def test_a_platform_with_nothing_cited_still_gets_its_disclosure() -> None:
    packs, skipped, removed = run_verify(
        draft_entry(disclosure_entry_ids=[], checklist_entry_ids=["spotify.o7"])
    )

    assert skipped == [] and removed == 1
    assert packs[0].checklist == [] and packs[0].ai_disclosure


def test_a_missing_entry_is_listed_and_entries_of_other_platforms_are_ignored() -> None:
    packs, skipped, removed = run_verify(draft_entry("apple_music"), eligible=SPOTIFY)

    assert packs == [] and removed == 0
    assert [(s.platform, s.reason) for s in skipped] == [(Platform.SPOTIFY, verify.NO_ENTRY)]


def test_for_a_duplicate_entry_the_first_one_wins() -> None:
    first = draft_entry(ai_disclosure="first")
    second = draft_entry(ai_disclosure="second")

    packs, _, _ = run_verify(first, second)

    assert packs[0].ai_disclosure == "first"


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
    assert f"- [ ] {OBLIGATION}\n  - From the Spotify check, required action" in text
    assert f"- Spotify check, required action: “{OBLIGATION}”" in text
    assert "## Not included" in text and "- Apple Music: " in text
    assert text.endswith("\n") and not text.endswith("\n\n")

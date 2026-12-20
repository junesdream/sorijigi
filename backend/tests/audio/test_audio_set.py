"""The Part 2 eval set: schema rules, license filter of ccMixter, the case list. No network."""

import sys
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).parents[2] / "evals"))

import audio_set_cases as cases  # noqa: E402
import audio_set_ccmixter as ccm  # noqa: E402
import audio_set_schema as schema  # noqa: E402
import audio_set_suno as suno  # noqa: E402
from audio_set_schema import Audio, Manifest, Relation, SetItem  # noqa: E402


def audio(n: int = 1) -> Audio:
    return Audio(kind="file", ref=f"x/{n}.mp3", sha256=f"{n:064x}", bytes=10, duration_s=90.0,
                 format="MP3")


def item(item_id: str, artist: str, role: str = "query", source: str = "fma", **kw) -> SetItem:
    base = dict(id=item_id, source=source, role=role, partition=schema.partition_of(artist),
                title="t", artist="a", artist_id=artist, license="CC-BY 4.0", license_url="u",
                page_url="p", audio=audio(abs(hash(item_id)) % 1000 + 1), attribution="x",
                genre="Rock")
    return SetItem(**(base | kw))


def manifest(items: list[SetItem], relations: list[Relation] | None = None) -> Manifest:
    return Manifest(created=date(2026, 12, 16), seed=0, sources={}, items=items,
                    relations=relations or [])


def test_partition_is_a_function_of_the_artist_only() -> None:
    assert schema.partition_of("fma:7") == schema.partition_of("fma:7")
    shares = [schema.partition_of(f"fma:{n}") == "dev" for n in range(2000)]
    assert 0.28 < sum(shares) / len(shares) < 0.38  # DEV_PERCENT is 33


def test_an_artist_cannot_be_in_both_partitions() -> None:
    other = "heldout" if schema.partition_of("fma:1") == "dev" else "dev"
    with pytest.raises(ValidationError, match="both partitions"):
        manifest([item("a", "fma:1"), item("b", "fma:1", partition=other)])


def test_the_single_ai_creator_is_exempt_from_the_artist_rule() -> None:
    tracks = [item(f"suno-{n}", "suno:creator", source="suno_cc", is_ai=True, ai_tool="Suno v5",
                   partition=p) for n, p in enumerate(("dev", "heldout"))]
    assert len(manifest(tracks).items) == 2


def test_ai_flag_and_tool_go_together() -> None:
    with pytest.raises(ValidationError, match="ai_tool"):
        item("a", "fma:1", is_ai=True)
    with pytest.raises(ValidationError, match="ai_tool"):
        item("a", "fma:1", ai_tool="Suno v5")


def test_a_relation_must_name_known_items() -> None:
    rel = Relation(kind="remix_of", child="a", parent="zzz", evidence="u")
    with pytest.raises(ValidationError, match="unknown item"):
        manifest([item("a", "fma:1")], [rel])


def entry(license_url: str = "https://creativecommons.org/licenses/by/3.0/", files=None) -> dict:
    mp3 = {"file_nicname": "mp3", "download_url": "https://x/a.mp3", "file_filesize": " (4.0MB)",
           "file_format_info": {"media-type": "audio"}, "file_extra": {"sha1": "ABC"}}
    return {"upload_id": 5, "upload_name": " Song ", "user_name": "u",
            "license_name": "Attribution", "license_url": license_url,
            "file_page_url": "https://x/5", "upload_tags": "remix",
            "files": [mp3] if files is None else files}


@pytest.mark.parametrize("url", [
    "https://creativecommons.org/licenses/by/3.0/",
    "http://creativecommons.org/licenses/by/4.0/",
    "https://creativecommons.org/publicdomain/zero/1.0/",
])
def test_ccmixter_keeps_cc_by_and_cc0(url: str) -> None:
    parsed = ccm.parse(entry(url))
    assert parsed is not None and parsed.title == "Song"


@pytest.mark.parametrize("url", [
    "https://creativecommons.org/licenses/by-nc/3.0/",
    "https://creativecommons.org/licenses/by-sa/3.0/",
    "https://creativecommons.org/licenses/by-nd/3.0/",
    "https://creativecommons.org/licenses/by-nc-sa/4.0/",
    "https://creativecommons.org/licenses/sampling+/1.0/",
    "",
])
def test_ccmixter_drops_every_other_license(url: str) -> None:
    assert ccm.parse(entry(url)) is None


def test_ccmixter_drops_stem_packs_and_oversized_files() -> None:
    mp3 = entry()["files"][0]
    assert ccm.parse(entry(files=[mp3, mp3])) is None  # two MP3s: which one is the song?
    assert ccm.parse(entry(files=[mp3 | {"file_filesize": " (30.0MB)"}])) is None
    assert ccm.parse(entry(files=[mp3 | {"file_is_remote": 1}])) is None
    assert ccm.parse(entry(files=[])) is None


def test_ccmixter_drops_a_file_that_is_not_audio_although_it_says_mp3() -> None:
    # Upload 6357 on ccMixter lists a .jpg under file_nicname "mp3".
    mp3 = entry()["files"][0]
    assert ccm.parse(entry(files=[mp3 | {"download_url": "https://x/cover.jpg"}])) is None
    assert ccm.parse(entry(files=[mp3 | {"file_format_info": {"media-type": "image"}}])) is None
    bare = {k: v for k, v in mp3.items() if k != "file_format_info"}
    assert ccm.parse(entry(files=[bare])) is None


def test_suno_pick_is_deterministic_and_capped_per_version() -> None:
    rows = [{"id": f"id{n}", "major_model_version": v, "status": "complete", "duration": "120",
             "title": "t"} for n, v in enumerate(["v5.5"] * 80 + ["v5"] * 80 + ["v2"] * 5)]
    first, second = suno.pick(rows, 0), suno.pick(rows, 0)
    assert first == second
    counts = {v: sum(r["major_model_version"] == v for r in first) for v in suno.PER_VERSION}
    assert counts["v5.5"] == 50 and counts["v5"] == 50 and counts["v2"] == 2
    assert suno.pick(rows, 1) != first  # another seed, another sample


def test_cases_cover_every_class_and_have_unique_ids() -> None:
    by_part = {"dev": [], "heldout": []}
    n = 0
    while min(len(v) for v in by_part.values()) < 6:  # 6 artists of each partition
        n += 1
        by_part[schema.partition_of(f"fma:{n}")].append(n)
    items = []
    for _part, ids in by_part.items():
        refs, rest = ids[:2], ids[2:6]
        items += [item(f"fma-r{i}", f"fma:{i}", "reference", album_id=f"fma:a{i}") for i in refs]
        items += [item(f"fma-q{i}", f"fma:{i}") for i in rest]
        # a track of a reference artist from another album: the same-artist negative
        items.append(item(f"fma-s{refs[0]}", f"fma:{refs[0]}", album_id="fma:other"))
    items += [item("ccm-1", "ccm:p", "reference", source="ccmixter"),
              item("ccm-2", "ccm:p", "query", source="ccmixter"),
              item("suno-1", "suno:creator", source="suno_cc", is_ai=True, ai_tool="Suno v5")]
    rel = [Relation(kind="acappella_of", child="ccm-2", parent="ccm-1", evidence="u")]
    listed = cases.build_cases(manifest(items, rel), 0)

    kinds = {c.kind for c in listed}
    assert {"exact_copy", "altered_copy", "mixed", "splice", "acappella", "negative",
            "negative_same_artist", "f_ai", "f_ai_codec", "f_human", "f_human_codec"} <= kinds
    assert len({c.case_id for c in listed}) == len(listed)
    by_id = {i.id: i for i in items}
    for c in listed:
        if c.partner:  # a host track never comes from the other partition or the same artist
            assert by_id[c.partner].partition == c.partition
            assert by_id[c.partner].artist_id != by_id[c.query].artist_id
    remix = next(c for c in listed if c.kind == "acappella")
    assert (remix.query, remix.expected) == ("ccm-2", "ccm-1")
    assert all(c.expected == "none" for c in listed if c.kind.startswith("negative"))


def test_ccmixter_parents_get_no_synthetic_copies() -> None:
    items = [item("ccm-1", "ccm:p", "reference", source="ccmixter")]
    assert [c for c in cases.build_cases(manifest(items), 0) if c.kind == "exact_copy"] == []


def test_fma_helpers() -> None:
    pytest.importorskip("pyarrow")
    import audio_set_fma as fma

    assert fma.label_agrees("CC-BY 3.0", "Attribution 3.0 International")
    assert not fma.label_agrees("CC-BY 3.0", "Attribution-NonCommercial 3.0 International")
    assert not fma.label_agrees("CC-BY 3.0", "Attribution-ShareAlike 3.0")
    assert fma.label_agrees("CC0 1.0", "CC0 1.0 Universal")
    top = {"17": "Folk", "10": "Pop", "76": "Pop", "103": "Folk"}
    assert fma.main_genre("Rock", "[17]", top) == "Rock"  # FMA's own top genre wins
    assert fma.main_genre("", "[17, 10, 76, 103]", top) == "Folk"  # tie: the first tagged
    assert fma.main_genre("", "[10, 76, 17]", top) == "Pop"  # majority
    assert fma.main_genre("", "[]", top) == ""

"""Ids for the entries of a report. The model cites an entry by id; the code looks the id up here.

An id is `<check>.<kind letter><n>`: `spotify.o1` is the first obligation of the Spotify check,
`license.m2` the second monetization condition of the license check, `youtube_channel.e1` the
first policy quote. The ids are built from the report only, so prompt and verification agree.
"""

from music_rights_agent.schemas.report import CheckResult
from music_rights_agent.schemas.upload_pack import EntryKind, PackEntry


def _texts(result: CheckResult) -> list[tuple[str, EntryKind, list[str]]]:
    return [
        ("o", "obligation", result.obligations),
        ("m", "monetization_condition", result.monetization_conditions),
        ("e", "evidence", [evidence.quote for evidence in result.evidence]),
    ]


def check_entries(result: CheckResult) -> list[PackEntry]:
    """The entries of one check, in report order."""
    check = str(result.check)
    return [
        PackEntry(id=f"{check}.{letter}{number}", check=result.check, kind=kind, text=text)
        for letter, kind, texts in _texts(result)
        for number, text in enumerate(texts, start=1)
    ]


def entry_index(usable: dict[str, CheckResult]) -> dict[str, PackEntry]:
    """Every entry of the usable checks by id."""
    return {
        entry.id: entry for result in usable.values() for entry in check_entries(result)
    }

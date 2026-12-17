"""The upload pack as one Markdown file (the download of the frontend), in the run's language.

The headings and labels are fixed texts (notes.py); the disclosure is the model's own sentence in
the run's language, and the entries are copied from the report (also in that language; the policy
quotes stay in the policy's language).
"""

from music_rights_agent.notes import text
from music_rights_agent.schemas.report import Verdict
from music_rights_agent.schemas.track import Language, Platform, TrackInput
from music_rights_agent.schemas.upload_pack import PackEntry, PlatformPack, UploadPack

# Platform names are product names: only the YouTube channel and the license check have words.
NAMES: dict[str, str] = {
    "license": "AI tool license",
    Platform.YOUTUBE_CHANNEL: "YouTube (channel)",
    Platform.YOUTUBE_MUSIC_CID: "YouTube Music / Content ID",
    Platform.SPOTIFY: "Spotify",
    Platform.APPLE_MUSIC: "Apple Music",
    Platform.DEEZER: "Deezer",
    Platform.SOUNDCLOUD: "SoundCloud",
}
TRANSLATED_NAMES = {"license": "name_license", Platform.YOUTUBE_CHANNEL: "name_youtube_channel"}


def _name(key: str, language: Language) -> str:
    """Display name of a check ("license" or a platform value) in `language`."""
    if key in TRANSLATED_NAMES:
        return text(TRANSLATED_NAMES[key], language)
    return NAMES[key]


def _verdict(verdict: Verdict, language: Language) -> str:
    return text(f"verdict_{verdict.value}", language)


def _origin(entry: PackEntry, language: Language) -> str:
    return text(
        "md_origin", language,
        name=_name(str(entry.check), language), kind=text(f"kind_{entry.kind}", language),
    )


def _platform_lines(entry: PlatformPack, language: Language) -> list[str]:
    lines = [f"## {_name(entry.platform.value, language)}", ""]
    lines += [text("md_final_verdict", language, verdict=_verdict(entry.verdict, language)), ""]
    lines += [f"### {text('md_disclosure', language)}", ""]
    lines += [f"> {line}" if line else ">" for line in entry.ai_disclosure.splitlines()]
    if entry.disclosure_sources:
        lines += ["", text("md_based_on", language), ""]
        for source in entry.disclosure_sources:
            lines.append(f"- {_origin(source, language)}: “{' '.join(source.text.split())}”")
    lines.append("")
    if entry.checklist:
        lines += [f"### {text('md_checklist', language)}", ""]
        for item in entry.checklist:
            origin = text("md_from", language, origin=_origin(item, language))
            lines += [f"- [ ] {' '.join(item.text.split())}", f"  - {origin}"]
        lines.append("")
    return lines


def render_markdown(pack: UploadPack, track: TrackInput) -> str:
    language = track.language
    title = text("md_title", language, title=track.title, artist=track.artist)
    lines = [f"# {title}", "", f"_{text('md_disclaimer', language)}_", ""]
    for entry in pack.platforms:
        lines += _platform_lines(entry, language)
    if pack.skipped:
        lines += [f"## {text('md_not_included', language)}", ""]
        lines += [f"- {_name(s.platform.value, language)}: {s.reason}" for s in pack.skipped]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"

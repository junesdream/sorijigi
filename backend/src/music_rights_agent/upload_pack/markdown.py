"""The upload pack as one Markdown file (the download of the frontend)."""

from music_rights_agent.schemas.report import Verdict
from music_rights_agent.schemas.track import Platform, TrackInput
from music_rights_agent.schemas.upload_pack import PackSource, PlatformPack, UploadPack

NAMES: dict[str, str] = {
    "license": "AI tool license",
    Platform.YOUTUBE_CHANNEL: "YouTube (channel)",
    Platform.YOUTUBE_MUSIC_CID: "YouTube Music / Content ID",
    Platform.SPOTIFY: "Spotify",
    Platform.APPLE_MUSIC: "Apple Music",
    Platform.DEEZER: "Deezer",
    Platform.SOUNDCLOUD: "SoundCloud",
}
VERDICTS = {
    Verdict.ALLOWED: "Allowed",
    Verdict.ALLOWED_WITH_CONDITIONS: "Allowed with conditions",
    Verdict.NOT_ALLOWED: "Not allowed",
    Verdict.UNCLEAR: "Unclear",
}


def _source(source: PackSource) -> str:
    return f"{NAMES[str(source.check)]} finding: “{' '.join(source.quote.split())}”"


def _platform_lines(entry: PlatformPack) -> list[str]:
    lines = [f"## {NAMES[entry.platform.value]}", ""]
    lines += [f"Final verdict: {VERDICTS[entry.verdict]}", ""]
    if entry.ai_disclosure:
        lines += ["### AI disclosure (copy and paste)", ""]
        lines += [f"> {line}" if line else ">" for line in entry.ai_disclosure.splitlines()]
        lines += ["", "Based on:", ""]
        lines += [f"- {_source(source)}" for source in entry.disclosure_sources]
        lines.append("")
    if entry.checklist:
        lines += ["### Upload checklist", ""]
        for item in entry.checklist:
            lines += [f"- [ ] {item.text}", f"  - Based on the {_source(item.source)}"]
        lines.append("")
    return lines


def render_markdown(pack: UploadPack, track: TrackInput) -> str:
    lines = [f"# Upload pack: {track.title} by {track.artist}", "", f"_{pack.disclaimer}_", ""]
    for entry in pack.platforms:
        lines += _platform_lines(entry)
    if pack.skipped:
        lines += ["## Not included", ""]
        lines += [f"- {NAMES[s.platform.value]}: {s.reason}" for s in pack.skipped]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"

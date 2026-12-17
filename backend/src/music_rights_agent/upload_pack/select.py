"""Which of the chosen platforms get a pack. Reads the final report; no judgement of its own."""

from music_rights_agent.notes import text
from music_rights_agent.schemas.report import CheckResult, Report, Verdict
from music_rights_agent.schemas.track import Platform
from music_rights_agent.schemas.upload_pack import SkippedPlatform

NOT_IN_REPORT = text("pack_not_in_report")  # English; the reasons are written in the run's language
NOT_FINISHED = text("pack_not_finished")
NOT_ALLOWED = text("pack_not_allowed")


def usable_results(report: Report) -> dict[str, CheckResult]:
    """The checks that finished (a stopped or failed check holds a placeholder verdict)."""
    return {str(result.check): result for result in report.checks if result.error is None}


def split_platforms(report: Report) -> tuple[list[Platform], list[SkippedPlatform]]:
    """The chosen (target) platforms: those with a finished check and a verdict other than
    not_allowed get a pack, the others are listed with the reason."""
    language = report.track.language

    def skip(platform: Platform, key: str) -> SkippedPlatform:
        return SkippedPlatform(platform=platform, reason=text(key, language))

    usable = usable_results(report)
    known = {str(result.check) for result in report.checks}
    eligible: list[Platform] = []
    skipped: list[SkippedPlatform] = []
    for platform in Platform:  # fixed order
        if platform not in report.track.target_platforms:
            continue
        if platform.value not in known:
            skipped.append(skip(platform, "pack_not_in_report"))
        elif platform.value not in usable:
            skipped.append(skip(platform, "pack_not_finished"))
        elif usable[platform.value].verdict is Verdict.NOT_ALLOWED:
            skipped.append(skip(platform, "pack_not_allowed"))
        else:
            eligible.append(platform)
    return eligible, skipped

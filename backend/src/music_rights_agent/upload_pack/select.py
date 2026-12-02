"""Which of the chosen platforms get a pack. Reads the final report; no judgement of its own."""

from music_rights_agent.schemas.report import CheckResult, Report, Verdict
from music_rights_agent.schemas.track import Platform
from music_rights_agent.schemas.upload_pack import SkippedPlatform

NOT_IN_REPORT = "this platform has no check in the report"
NOT_FINISHED = "its check did not finish, so there is no finding to base a pack on"
NOT_ALLOWED = "the final verdict is not allowed: fix the required actions of the report first"


def usable_results(report: Report) -> dict[str, CheckResult]:
    """The checks that finished (a stopped or failed check holds a placeholder verdict)."""
    return {str(result.check): result for result in report.checks if result.error is None}


def split_platforms(report: Report) -> tuple[list[Platform], list[SkippedPlatform]]:
    """The chosen (target) platforms: those with a finished check and a verdict other than
    not_allowed get a pack, the others are listed with the reason."""
    usable = usable_results(report)
    known = {str(result.check) for result in report.checks}
    eligible: list[Platform] = []
    skipped: list[SkippedPlatform] = []
    for platform in Platform:  # fixed order
        if platform not in report.track.target_platforms:
            continue
        if platform.value not in known:
            skipped.append(SkippedPlatform(platform=platform, reason=NOT_IN_REPORT))
        elif platform.value not in usable:
            skipped.append(SkippedPlatform(platform=platform, reason=NOT_FINISHED))
        elif usable[platform.value].verdict is Verdict.NOT_ALLOWED:
            skipped.append(SkippedPlatform(platform=platform, reason=NOT_ALLOWED))
        else:
            eligible.append(platform)
    return eligible, skipped

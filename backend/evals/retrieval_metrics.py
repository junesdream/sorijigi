"""Rank and hit helpers of evals/retrieval_eval.py. Pure functions: no index, no API calls."""

Result = tuple[str, str, float]  # (file, section, score) of a returned chunk


def rank_of(
    results: list[Result], expected_file: str, expected_section: str | None = None
) -> int | None:
    """1-based position of the first chunk from `expected_file`; with `expected_section` the chunk
    must also be that section. None when no returned chunk matches."""
    for rank, (file, section, _) in enumerate(results, 1):
        if file == expected_file and (expected_section is None or section == expected_section):
            return rank
    return None


def hit(rank: int | None, k: int) -> int:
    """1 if the expected chunk is among the first k returned, else 0."""
    return int(rank is not None and rank <= k)


def fraction(values: list[int | str]) -> str:
    """'hits/scored (percent)' over the scored values; "" means not scored (e.g. no section)."""
    scored = [v for v in values if v != ""]
    if not scored:
        return "n/a"
    hits = sum(scored)
    return f"{hits}/{len(scored)} ({100 * hits / len(scored):.0f} %)"

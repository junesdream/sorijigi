"""Rank, hit and ranking helpers of evals/retrieval_eval.py. Pure functions: no index, no API."""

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


def rank_of_any(
    results: list[Result], expected_file: str, sections: tuple[str, ...] = ()
) -> int | None:
    """Like `rank_of`, but any of several acceptable sections counts (no sections = the file)."""
    if not sections:
        return rank_of(results, expected_file)
    ranks = [r for r in (rank_of(results, expected_file, s) for s in sections) if r is not None]
    return min(ranks) if ranks else None


def reciprocal_rank(rank: int | None) -> float:
    """1 / rank of the first match in the ranked list; 0 when it is not in the list."""
    return 1 / rank if rank else 0.0


def distinct_sections(results: list[Result]) -> list[Result]:
    """The ranked list with every (file, section) once, at its first position. A chunking that
    cuts a section into several chunks must not fill the top 3 with one section."""
    seen: set[tuple[str, str]] = set()
    unique: list[Result] = []
    for file, section, score in results:
        if (file, section) not in seen:
            seen.add((file, section))
            unique.append((file, section, score))
    return unique


def pool_sizes(sources_of_chunks: list[str]) -> dict[str, int]:
    """Chunks per source id (the candidates a filtered search can return at all)."""
    sizes: dict[str, int] = {}
    for source in sources_of_chunks:
        sizes[source] = sizes.get(source, 0) + 1
    return sizes

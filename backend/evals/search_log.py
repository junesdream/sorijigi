"""The retrieved-chunk log of an end-to-end run: which check made which search (plan section 7).

`run_cases.py` captures every `search_policy` trace of a case (rag/trace.py); the trace knows the
sources it searched, and the sources tell the check: a platform node has its own list
(`PLATFORM_SOURCES`), the license node searches the one source of the AI tool."""

from pathlib import Path

from music_rights_agent.graph.nodes.license import TOOLS_WITH_TERMS
from music_rights_agent.graph.nodes.platform import PLATFORM_SOURCES
from music_rights_agent.schemas.experiment import CheckSearch, SearchLog
from music_rights_agent.schemas.retrieval import SearchTrace

LICENSE_SOURCES = {tool.value for tool in TOOLS_WITH_TERMS}


def check_of_sources(sources: list[str] | None) -> str:
    if sources:
        for platform, platform_sources in PLATFORM_SOURCES.items():
            if sources == platform_sources:
                return str(platform.value)
        if len(sources) == 1 and sources[0] in LICENSE_SOURCES:
            return "license"
    return "unknown"


def entries_of(case_id: str, run: int, traces: list[SearchTrace]) -> list[CheckSearch]:
    """`run` is 1-based, like in the result file."""
    return [CheckSearch(case_id=case_id, run=run, check=check_of_sources(t.sources), trace=t)
            for t in traces]


def write_search_log(path: Path, variant: str, chunking: str, entries: list[CheckSearch]) -> None:
    log = SearchLog(variant=variant, chunking=chunking, searches=entries)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(log.model_dump_json(indent=1) + "\n", encoding="utf-8")

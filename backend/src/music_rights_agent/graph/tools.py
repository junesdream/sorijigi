"""Policy search tool for the check agents. Sources are fixed by code; the LLM picks the query."""

from langchain_core.tools import BaseTool, tool

from music_rights_agent.rag import retriever


def _format_chunk(doc, score: float) -> str:
    meta = doc.metadata
    return (
        f"chunk_id: {meta.get('chunk_id')}\n"
        f"file: {meta.get('file')}\n"
        f"url: {meta.get('url')}\n"
        f"section: {meta.get('section')}\n"
        f"relevance: {score:.2f}\n"
        f"text:\n{doc.page_content}"
    )


def make_search_tool(sources: list[str]) -> BaseTool:
    fixed_sources = list(sources)

    @tool(
        "search_policy",
        description=(
            "Search the policy snapshots of "
            + ", ".join(fixed_sources)
            + ". Input: a natural-language query. Returns matching chunks with chunk_id, file, "
            "url, section and the exact text to quote from."
        ),
    )
    def search_policy(query: str) -> str:
        results = retriever.search_policy(query, fixed_sources)
        if not results:
            return "No matching policy text found."
        return "\n\n---\n\n".join(_format_chunk(doc, score) for doc, score in results)

    return search_policy

"""Shared helpers of the retrieval_mode=fixed tests: fake policy chunks, track, fake retriever."""

from langchain_core.documents import Document

from music_rights_agent.schemas.track import TrackInput

EMAIL = "support@example.com"


def doc(chunk_id: str, text: str = "Some policy text.", section: str = "Rules") -> Document:
    return Document(
        page_content=text,
        metadata={
            "chunk_id": chunk_id, "file": f"{chunk_id}.md", "url": f"https://x/{chunk_id}",
            "section": section,
        },
    )


def make_track(notes: str = "") -> TrackInput:
    return TrackInput(
        title="Song", artist="Artist", ai_tool="suno", target_platforms=["spotify"],
        monetize=True, notes=notes,
    )


class Searches:
    """A fake retriever.search_policy: records the calls, returns scripted hits per query."""

    def __init__(self, hits_by_query: dict[str, list[Document]] | None = None) -> None:
        self.calls: list[tuple] = []
        self.hits_by_query = hits_by_query or {}

    def __call__(self, query, sources, *args, **kwargs):
        self.calls.append((query, sources, args, kwargs))
        docs = self.hits_by_query.get(query, [doc("a::1")])
        return [(d, 0.9 - 0.1 * i) for i, d in enumerate(docs)]

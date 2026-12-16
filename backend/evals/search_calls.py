"""What the search tool returned during an eval run: the query of a call and its chunks
(parsed from the tool's text), for `run_cases.py --verbose` and the verbose output."""

import ast
from dataclasses import dataclass, field


@dataclass
class SearchCall:
    """One search_policy call of a check: the query the agent wrote and the chunks it got."""

    query: str
    chunks: list[str] = field(default_factory=list)  # "file::section (relevance)", best first


def query_of(input_str: str, inputs: dict | None = None) -> str:
    """The query text of a search_policy tool call (LangChain passes it as a dict repr)."""
    if inputs and isinstance(inputs.get("query"), str):
        return inputs["query"]
    try:
        parsed = ast.literal_eval(input_str)
    except (ValueError, SyntaxError):
        return input_str
    return parsed["query"] if isinstance(parsed, dict) and "query" in parsed else input_str


def parse_chunks(tool_output: str) -> list[str]:
    """'file::section (relevance)' of every chunk in the text the search tool returned."""
    chunks = []
    for block in tool_output.split("\n\n---\n\n"):
        header = block.split("\ntext:", 1)[0]  # the chunk text itself may contain "file: ..."
        fields = dict(ln.split(": ", 1) for ln in header.splitlines() if ": " in ln)
        if "file" in fields:
            chunks.append(
                f"{fields['file']}::{fields.get('section', '?')} ({fields.get('relevance', '?')})"
            )
    return chunks

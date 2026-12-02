"""The policy snapshots of data/policies: front matter (source, url, as_of) and the text."""

from dataclasses import dataclass
from pathlib import Path

import frontmatter


@dataclass(frozen=True)
class Snapshot:
    file: str
    source: str | None
    title: str | None
    url: str | None
    as_of: str | None
    text: str  # the body (Markdown), as ingested


def _meta(post: frontmatter.Post, key: str) -> str | None:
    value = post.metadata.get(key)
    return None if value is None else str(value)  # dates in the front matter become strings


def load_snapshots(policies_dir: Path) -> list[Snapshot]:
    """Every snapshot, in file name order."""
    snapshots = []
    for path in sorted(policies_dir.glob("*.md")):
        post = frontmatter.load(path)
        snapshots.append(
            Snapshot(
                file=path.name,
                source=_meta(post, "source"),
                title=_meta(post, "title"),
                url=_meta(post, "url"),
                as_of=_meta(post, "as_of"),
                text=post.content,
            )
        )
    return snapshots

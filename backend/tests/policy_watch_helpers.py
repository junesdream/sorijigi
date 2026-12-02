"""Shared helpers of the policy watcher tests: snapshot files, fake pages, a fake web (no network).

The "web" is an httpx.MockTransport: a page is only served for a URL that a test registered,
every other URL answers 404, and every requested URL is recorded.
"""

from pathlib import Path

import httpx

SECTIONS = {
    "AI credits": [
        "Creators must label AI generated vocals with an AI credit when they upload a track.",
        "Tracks without the credit can be removed from editorial playlists.",
    ],
    "Payouts": [
        "Monetization is available for tracks that carry the correct credits and meet the "
        "minimum stream threshold.",
    ],
}
URL = "https://policy.example.com/ai-credits"
OTHER_URL = "https://help.example.org/payouts"
NAV = "<nav>Home Pricing Help Sign in to your account today</nav>"
FOOTER = "<footer>Copyright 2026 Example Inc. All rights reserved worldwide.</footer>"


def snapshot_md(url: str | None = URL, sections: dict = SECTIONS) -> str:
    """A snapshot file: front matter, a title and "##" sections (with a gap marker)."""
    front = ["---", "source: spotify", 'title: "Example policy"']
    front += [f"url: {url}"] if url else []
    front += ["as_of: 2026-11-26", "---", "", "# Example policy (excerpts)", ""]
    body: list[str] = []
    for name, paragraphs in sections.items():
        body += [f"## {name}", "", *[f"{p}\n" for p in paragraphs], "[…]", ""]
    return "\n".join([*front, *body])


def write_snapshot(policies: Path, name: str, url: str | None = URL, **kwargs) -> Path:
    policies.mkdir(parents=True, exist_ok=True)
    path = policies / name
    path.write_text(snapshot_md(url, **kwargs), encoding="utf-8")
    return path


def page_html(sections: dict = SECTIONS, extra: str = "") -> bytes:
    """A live page: navigation, the sections (with bold text and a link) and a footer around."""
    parts = [NAV, "<h1>Example policy</h1>"]
    for name, paragraphs in sections.items():
        parts.append(f"<h2>{name}</h2>")
        parts += [f"<p><b>{p.split(' ', 1)[0]}</b> {p.split(' ', 1)[1]}</p>" for p in paragraphs]
    parts += [extra, FOOTER]
    return f"<html><body>{''.join(parts)}</body></html>".encode()


def html(body: bytes, status: int = 200, **headers) -> httpx.Response:
    return httpx.Response(
        status, content=body, headers={"content-type": "text/html; charset=utf-8", **headers}
    )


class FakeWeb:
    """Routes by URL: a Response, an Exception to raise, or a function of the request."""

    def __init__(self, routes: dict | None = None) -> None:
        self.routes = routes or {}
        self.requested: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.requested.append(url)
        route = self.routes.get(url, httpx.Response(404))
        if isinstance(route, Exception):
            raise route
        return route(request) if callable(route) else route

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self), follow_redirects=False)


CHANGED = {
    "AI credits": [SECTIONS["AI credits"][0].replace("must", "may"), SECTIONS["AI credits"][1]],
    "Payouts": SECTIONS["Payouts"],
}
SCRIPT_PAGE = (b"<html><body><p>Please enable JavaScript to view this page properly.</p>"
               b"</body></html>")


def write_policies(policies: Path) -> None:
    """a: live page is the same; b: one word changed; c: 404; d: another page; e: no url."""
    write_snapshot(policies, "a_same.md", "https://policy.example.com/a")
    write_snapshot(policies, "b_changed.md", "https://policy.example.com/b")
    write_snapshot(policies, "c_gone.md", "https://help.example.org/c")
    write_snapshot(policies, "d_other.md", "https://policy.example.com/d")
    write_snapshot(policies, "e_nourl.md", url=None)


def policy_web() -> FakeWeb:
    return FakeWeb({
        "https://policy.example.com/a": html(page_html()),
        "https://policy.example.com/b": html(page_html(CHANGED)),
        "https://policy.example.com/d": html(SCRIPT_PAGE),
    })

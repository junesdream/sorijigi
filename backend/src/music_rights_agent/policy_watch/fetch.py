"""Fetches the live page of a snapshot. Only the hosts of the snapshots' own URLs are allowed.

The URLs come from the snapshots' front matter (our own files), never from a request. The
allow-list still applies to every redirect hop, so a page cannot send the watcher elsewhere
(another host, plain http, a non-standard port). The size is capped while reading. The text of
a FetchError is safe to show: the exception text of the HTTP library stays in the log.
"""

import asyncio
import logging
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx

logger = logging.getLogger(__name__)

USER_AGENT = "music-rights-policy-watch/1.0"
MAX_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 3
HTML_TYPES = ("text/html", "application/xhtml+xml")


class FetchError(RuntimeError):
    """The page could not be fetched; the message says why, in a fixed text."""


@dataclass(frozen=True)
class Page:
    body: bytes
    charset: str | None
    final_url: str


def host_of(url: str) -> str:
    """The lower-case host without a leading "www." ("" if the URL has none)."""
    host = (urlsplit(url).hostname or "").lower()
    return host.removeprefix("www.")


def allowed_hosts(urls: list[str | None]) -> set[str]:
    return {host for url in urls if url and (host := host_of(url))}


def _check_url(url: str, hosts: set[str]) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise FetchError("only https URLs are fetched")
    try:
        port = parts.port
    except ValueError as exc:  # e.g. "https://host:abc/"
        raise FetchError("the URL is not valid") from exc
    if parts.username or parts.password or port not in (None, 443):
        raise FetchError("the URL has credentials or a non-standard port")
    if host_of(url) not in hosts:
        raise FetchError(f"{host_of(url) or 'this host'} is not a domain of the snapshots")


async def _read_limited(response: httpx.Response) -> bytes:
    body = bytearray()
    async for chunk in response.aiter_bytes():
        body += chunk
        if len(body) > MAX_BYTES:
            raise FetchError(f"the page is larger than {MAX_BYTES // 1024} KiB")
    return bytes(body)


async def _get(client: httpx.AsyncClient, url: str, hosts: set[str]) -> Page:
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        _check_url(current, hosts)
        async with client.stream("GET", current, headers={"User-Agent": USER_AGENT}) as response:
            if response.is_redirect:
                current = urljoin(current, response.headers["location"])  # is_redirect: it is set
                continue
            if response.status_code != 200:
                raise FetchError(f"the server answered HTTP {response.status_code}")
            content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
            if content_type not in HTML_TYPES:
                raise FetchError(f"the page is not HTML ({content_type or 'no content type'})")
            return Page(await _read_limited(response), response.charset_encoding, current)
    raise FetchError("too many redirects")


async def fetch_page(
    client: httpx.AsyncClient, url: str, hosts: set[str], timeout_s: float
) -> Page:
    """The page behind `url`. Raises FetchError. `timeout_s` limits each request and, times
    three (a few redirects), the whole fetch."""
    try:
        async with asyncio.timeout(timeout_s * 3):
            return await _get(client, url, hosts)
    except FetchError:
        raise
    except (httpx.TimeoutException, TimeoutError) as exc:
        raise FetchError("the request timed out") from exc
    except httpx.HTTPError as exc:
        logger.warning("Policy fetch failed for %s: %s", url, exc)
        raise FetchError(f"the request failed ({type(exc).__name__})") from exc


def make_client(timeout_s: float) -> httpx.AsyncClient:
    """The HTTP client of one check: no automatic redirects (every hop is checked above)."""
    return httpx.AsyncClient(timeout=httpx.Timeout(timeout_s), follow_redirects=False)

"""Policy watcher: fetching is limited to the snapshots' domains (MockTransport, no network)."""

import httpx
import pytest
from policy_watch_helpers import FakeWeb, html, page_html

from music_rights_agent.policy_watch import fetch
from music_rights_agent.policy_watch.convert import html_to_markdown
from music_rights_agent.policy_watch.fetch import FetchError, allowed_hosts, fetch_page, host_of

URL = "https://policy.example.com/a"
HOSTS = {"policy.example.com", "help.example.org"}


async def get(web: FakeWeb, url: str = URL) -> fetch.Page:
    async with web.client() as client:
        return await fetch_page(client, url, HOSTS, timeout_s=5)


async def refused(web: FakeWeb, url: str = URL) -> str:
    with pytest.raises(FetchError) as caught:
        await get(web, url)
    return str(caught.value)


def test_hosts_are_lower_case_and_without_www() -> None:
    assert host_of("https://WWW.Example.com/x?y=1") == "example.com"
    assert host_of("not a url") == ""
    assert allowed_hosts([URL, None, "https://www.policy.example.com/b", ""]) == {
        "policy.example.com"
    }


async def test_a_page_is_returned_with_its_final_url() -> None:
    web = FakeWeb({URL: html(b"<p>hello</p>")})

    page = await get(web)

    assert page.body == b"<p>hello</p>" and page.final_url == URL and page.charset == "utf-8"
    assert web.requested == [URL]


async def test_a_redirect_to_another_snapshot_domain_is_followed() -> None:
    target = "https://help.example.org/b"
    web = FakeWeb({URL: httpx.Response(302, headers={"location": target}), target: html(b"ok")})

    assert (await get(web)).final_url == target


async def test_a_relative_redirect_stays_on_the_host() -> None:
    web = FakeWeb({
        URL: httpx.Response(301, headers={"location": "/moved"}),
        "https://policy.example.com/moved": html(b"ok"),
    })

    assert (await get(web)).final_url == "https://policy.example.com/moved"


async def test_a_redirect_to_a_foreign_host_is_refused_and_never_requested() -> None:
    web = FakeWeb({URL: httpx.Response(302, headers={"location": "https://evil.test/login"})})

    message = await refused(web)

    assert "evil.test is not a domain of the snapshots" in message
    assert web.requested == [URL]  # the foreign host was not contacted


async def test_a_url_of_a_foreign_host_is_refused_before_any_request() -> None:
    web = FakeWeb()

    assert "not a domain" in await refused(web, "https://evil.test/a")
    assert web.requested == []


@pytest.mark.parametrize("url", [
    "http://policy.example.com/a",  # plain http
    "https://user:pw@policy.example.com/a",  # credentials
    "https://policy.example.com:8443/a",  # other port
    "https://policy.example.com:abc/a",  # not a port at all
])
async def test_only_plain_https_urls_are_fetched(url) -> None:
    web = FakeWeb()

    await refused(web, url)

    assert web.requested == []


async def test_a_redirect_loop_stops() -> None:
    web = FakeWeb({URL: httpx.Response(302, headers={"location": URL})})

    assert await refused(web) == "too many redirects"
    assert len(web.requested) == fetch.MAX_REDIRECTS + 1


async def test_an_error_status_is_refused() -> None:
    assert await refused(FakeWeb({URL: httpx.Response(503)})) == "the server answered HTTP 503"


async def test_a_page_that_is_not_html_is_refused() -> None:
    pdf = httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"})

    assert "not HTML (application/pdf)" in await refused(FakeWeb({URL: pdf}))


async def test_a_page_over_the_size_limit_is_refused_while_reading() -> None:
    big = html(b"x" * (fetch.MAX_BYTES + 1))

    assert "larger than" in await refused(FakeWeb({URL: big}))


async def test_a_timeout_is_a_fixed_text() -> None:
    web = FakeWeb({URL: httpx.ReadTimeout("slow")})

    assert await refused(web) == "the request timed out"


async def test_a_network_error_does_not_leak_its_text() -> None:
    web = FakeWeb({URL: httpx.ConnectError("secret internal detail 10.0.0.5")})

    message = await refused(web)

    assert message == "the request failed (ConnectError)" and "10.0.0.5" not in message


async def test_the_watcher_names_itself_without_personal_details() -> None:
    seen = {}

    def respond(request: httpx.Request) -> httpx.Response:
        seen.update(request.headers)
        return html(page_html())

    await get(FakeWeb({URL: respond}))

    assert seen["user-agent"] == fetch.USER_AGENT and "@" not in seen["user-agent"]


# --- conversion -------------------------------------------------------------------------------


def test_markitdown_turns_html_into_markdown_without_scripts_and_styles() -> None:
    body = (b"<html><head><style>.x{color:red}</style><script>var secret=1</script></head><body>"
            b"<h2>AI labels</h2><p>Creators must <b>disclose</b> <a href='https://x.y'>AI use"
            b"</a> in the \xe2\x80\x9cupload\xe2\x80\x9d form.</p></body></html>")

    text = html_to_markdown(body, "utf-8")

    assert "## AI labels" in text and "**disclose**" in text and "[AI use](https://x.y)" in text
    assert "secret" not in text and "color" not in text

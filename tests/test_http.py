import base64
from contextlib import asynccontextmanager

import httpx2
import pytest
from asyncgh import GhError, GitHubClient

from awesome_hs2_tools.http import gh_file, gh_paths, gh_repo, gh_search_topic


@pytest.fixture
def github(monkeypatch):
    """Answer a real client's requests from a handler instead of the network."""

    @asynccontextmanager
    async def serve(handler):
        async def handle(_transport, request):
            return handler(request)

        monkeypatch.setattr(httpx2.AsyncHTTPTransport, "handle_async_request", handle)
        async with GitHubClient(token="t", max_retries=0) as client:
            yield client

    return serve


def search_results(total):
    """A handler serving a search with this many matches, 100 to a page."""

    def handler(request):
        assert request.url.params["q"] == "topic:hammerspoon2"
        page = int(request.url.params.get("page", 1))
        items = [{"id": i} for i in range((page - 1) * 100, min(page * 100, total))]
        url = request.url.copy_set_param("page", page + 1)
        headers = {"Link": f'<{url}>; rel="next"'} if page * 100 < total else {}
        body = {"total_count": total, "incomplete_results": False, "items": items}
        return httpx2.Response(200, headers=headers, json=body)

    return handler


async def test_search_returns_the_repositories_from_every_page(github):
    async with github(search_results(150)) as client:
        result = await gh_search_topic(client, "hammerspoon2")
    assert [r["id"] for r in result] == list(range(150))


async def test_search_refuses_results_cut_off_at_githubs_limit(github):
    async with github(search_results(1000)) as client:
        with pytest.raises(GhError, match="hammerspoon2"):
            await gh_search_topic(client, "hammerspoon2")


async def test_paths_lists_files_only(github):
    tree = [{"type": "tree", "path": "lib"}, {"type": "blob", "path": "lib/a.js"}]

    def handler(request):
        assert request.url.path == "/repos/x/a/git/trees/HEAD"
        return httpx2.Response(200, json={"truncated": False, "tree": tree})

    async with github(handler) as client:
        assert await gh_paths(client, "x/a") == ["lib/a.js"]


async def test_paths_of_an_empty_repo_is_empty(github):
    async with github(lambda _: httpx2.Response(409)) as client:
        assert await gh_paths(client, "x/empty") == []


async def test_paths_refuses_a_tree_cut_off_by_github(github):
    def handler(_):
        return httpx2.Response(200, json={"truncated": True, "tree": []})

    async with github(handler) as client:
        with pytest.raises(GhError, match="x/huge") as error:
            await gh_paths(client, "x/huge")
    assert error.value.status_code == 200  # so that only this repository is skipped


async def test_file_quotes_the_path_and_decodes_the_text(github):
    def handler(request):
        assert request.url.raw_path == b"/repos/x/a/contents/A%20%23B.spoon2/spoon.json"
        content = base64.encodebytes('{"author": "Zoë"}'.encode()).decode()
        return httpx2.Response(200, json={"encoding": "base64", "content": content})

    async with github(handler) as client:
        assert await gh_file(client, "x/a", "A #B.spoon2/spoon.json") == '{"author": "Zoë"}'


async def test_server_errors_are_raised(github):
    async with github(lambda _: httpx2.Response(500)) as client:
        with pytest.raises(GhError):
            await gh_paths(client, "x/a")


async def test_repo_is_none_once_deleted(github):
    async with github(lambda _: httpx2.Response(404)) as client:
        assert await gh_repo(client, "x/gone") is None


async def test_repo_returns_its_metadata(github):
    async with github(lambda _: httpx2.Response(200, json={"full_name": "x/a"})) as client:
        assert await gh_repo(client, "x/a") == {"full_name": "x/a"}


async def test_file_without_content_is_empty(github):
    def handler(_):
        return httpx2.Response(200, json={"type": "symlink", "target": "../gone.json"})

    async with github(handler) as client:
        assert await gh_file(client, "x/a", "spoon.json") == ""


async def test_repo_errors_other_than_not_found_are_raised(github):
    async with github(lambda _: httpx2.Response(403)) as client:
        with pytest.raises(GhError):
            await gh_repo(client, "x/a")


async def test_file_that_is_not_text_is_empty(github):
    def handler(_):
        content = base64.b64encode(b"\xff\xfe").decode()
        return httpx2.Response(200, json={"encoding": "base64", "content": content})

    async with github(handler) as client:
        assert await gh_file(client, "x/a", "spoon.json") == ""


async def test_missing_file_is_an_error(github):
    async with github(lambda _: httpx2.Response(404)) as client:
        with pytest.raises(GhError):
            await gh_file(client, "x/a", "spoon.json")

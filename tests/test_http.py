import base64
from contextlib import asynccontextmanager

import httpx2
import pytest
from asyncgh import GhError, GitHubClient

from awesome_hs2_tools.http import (
    IncompleteSearchError,
    gh_file,
    gh_paths,
    gh_repo,
    gh_search_topic,
)


@pytest.fixture
def github(monkeypatch):
    """Answer a real client's requests from a handler instead of the network."""

    @asynccontextmanager
    async def serve(handler, max_retries=0):
        async def handle(_transport, request):
            return handler(request)

        monkeypatch.setattr(httpx2.AsyncHTTPTransport, "handle_async_request", handle)
        async with GitHubClient(token="t", max_retries=max_retries) as client:
            yield client

    return serve


async def test_search_follows_pages_until_every_result_is_read(github):
    def handler(request):
        assert request.headers["Authorization"] == "Bearer t"
        assert request.url.params["q"] == "topic:hammerspoon2"
        page = int(request.url.params["page"])
        items = [{"id": i} for i in range((page - 1) * 100, min(page * 100, 150))]
        return httpx2.Response(
            200, json={"total_count": 150, "incomplete_results": False, "items": items}
        )

    async with github(handler) as client:
        result = await gh_search_topic(client, "hammerspoon2")
    assert [r["id"] for r in result] == list(range(150))


async def test_search_refuses_results_github_marks_incomplete(github):
    def handler(_):
        return httpx2.Response(
            200, json={"total_count": 1, "incomplete_results": True, "items": []}
        )

    async with github(handler) as client:
        with pytest.raises(IncompleteSearchError):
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


async def test_paths_warns_when_github_truncates_the_tree(github, capsys):
    def handler(_):
        return httpx2.Response(200, json={"truncated": True, "tree": []})

    async with github(handler) as client:
        await gh_paths(client, "x/huge")
    assert "x/huge" in capsys.readouterr().err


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


async def test_repo_is_found_under_its_new_name_after_a_rename(github):
    def handler(request):
        if request.url.path == "/repos/x/old":
            location = "https://api.github.com/repositories/1"
            return httpx2.Response(301, headers={"Location": location})
        assert request.url.path == "/repositories/1"
        return httpx2.Response(200, json={"full_name": "x/new"})

    async with github(handler) as client:
        assert await gh_repo(client, "x/old") == {"full_name": "x/new"}


async def test_the_token_is_not_sent_to_another_host(github):
    def handler(request):
        assert request.url.host == "api.github.com"
        return httpx2.Response(301, headers={"Location": "https://api.github.com.evil.test/"})

    async with github(handler) as client:
        with pytest.raises(GhError):
            await gh_repo(client, "x/old")


async def test_a_passing_failure_is_retried(github):
    responses = [
        httpx2.Response(502, headers={"Retry-After": "0"}),
        httpx2.Response(200, json={"full_name": "x/a"}),
    ]
    async with github(lambda _: responses.pop(0), max_retries=1) as client:
        assert await gh_repo(client, "x/a") == {"full_name": "x/a"}

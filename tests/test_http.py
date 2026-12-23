import subprocess
from unittest.mock import patch

import httpx2
import pytest

from awesome_hs2_tools.http import (
    IncompleteSearchError,
    gh_file,
    gh_paths,
    gh_repo,
    gh_search_topic,
    github_token,
)


@pytest.fixture(autouse=True)
def _token(monkeypatch):
    github_token.cache_clear()
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    yield
    github_token.cache_clear()


def _client(handler) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(transport=httpx2.MockTransport(handler))


def test_token_falls_back_to_the_gh_cli(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN")
    done = subprocess.CompletedProcess(args=[], returncode=0, stdout="from-gh\n", stderr="")
    with patch("subprocess.run", return_value=done):
        assert github_token() == "from-gh"


async def test_search_follows_pages_until_every_result_is_read():
    def handler(request):
        assert request.headers["Authorization"] == "Bearer t"
        assert request.url.params["q"] == "topic:hammerspoon2"
        page = int(request.url.params["page"])
        items = [{"id": i} for i in range((page - 1) * 100, min(page * 100, 150))]
        return httpx2.Response(
            200, json={"total_count": 150, "incomplete_results": False, "items": items}
        )

    async with _client(handler) as client:
        result = await gh_search_topic(client, "hammerspoon2")
    assert [r["id"] for r in result] == list(range(150))


async def test_search_refuses_results_github_marks_incomplete():
    def handler(_):
        return httpx2.Response(
            200, json={"total_count": 1, "incomplete_results": True, "items": []}
        )

    async with _client(handler) as client:
        with pytest.raises(IncompleteSearchError):
            await gh_search_topic(client, "hammerspoon2")


async def test_paths_lists_files_only():
    tree = [{"type": "tree", "path": "lib"}, {"type": "blob", "path": "lib/a.js"}]

    def handler(request):
        assert request.url.path == "/repos/x/a/git/trees/HEAD"
        return httpx2.Response(200, json={"truncated": False, "tree": tree})

    async with _client(handler) as client:
        assert await gh_paths(client, "x/a") == ["lib/a.js"]


async def test_paths_of_an_empty_repo_is_empty():
    async with _client(lambda _: httpx2.Response(409)) as client:
        assert await gh_paths(client, "x/empty") == []


async def test_paths_warns_when_github_truncates_the_tree(capsys):
    def handler(_):
        return httpx2.Response(200, json={"truncated": True, "tree": []})

    async with _client(handler) as client:
        await gh_paths(client, "x/huge")
    assert "x/huge" in capsys.readouterr().err


async def test_file_quotes_the_path_and_returns_raw_text():
    def handler(request):
        assert request.url.raw_path == b"/repos/x/a/contents/A%20%23B.spoon2/spoon.json"
        assert request.headers["Accept"] == "application/vnd.github.raw+json"
        return httpx2.Response(200, text="{}")

    async with _client(handler) as client:
        assert await gh_file(client, "x/a", "A #B.spoon2/spoon.json") == "{}"


async def test_server_errors_are_raised():
    async with _client(lambda _: httpx2.Response(500)) as client:
        with pytest.raises(httpx2.HTTPStatusError):
            await gh_paths(client, "x/a")


async def test_repo_is_none_once_deleted():
    async with _client(lambda _: httpx2.Response(404)) as client:
        assert await gh_repo(client, "x/gone") is None


async def test_repo_returns_its_metadata():
    async with _client(lambda _: httpx2.Response(200, json={"full_name": "x/a"})) as client:
        assert await gh_repo(client, "x/a") == {"full_name": "x/a"}

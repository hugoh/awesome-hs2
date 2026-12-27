"""The GitHub API calls discovery makes, isolated here so tests mock one place."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from http import HTTPStatus
from typing import Any

from asyncgh import GhError, GitHubClient, file_text, raise_for_error

SEARCH_RESULT_LIMIT = 1000

# Keep well under GitHub's secondary (abuse-detection) rate limit, which
# throttles bursts of concurrent requests independently of the 5000/hr quota.
MAX_CONCURRENCY = 8


async def parallel_map[T, R](fn: Callable[[T], Awaitable[R]], items: Iterable[T]) -> list[R]:
    """Await fn(item) for every item concurrently, preserving input order in the result."""
    semaphore = asyncio.Semaphore(MAX_CONCURRENCY)

    async def run_one(item: T) -> R:
        async with semaphore:
            return await fn(item)

    return await asyncio.gather(*(run_one(item) for item in items))


async def gh_search_topic(client: GitHubClient, topic: str) -> list[dict[str, Any]]:
    params = {"q": f"topic:{topic}", "per_page": 100}
    repos = await client.paginated("GET", "/search/repositories", params=params, key="items")
    if len(repos) >= SEARCH_RESULT_LIMIT:
        raise GhError(f"topic {topic} has more repositories than a GitHub search returns")
    return repos


async def gh_repo(client: GitHubClient, repo: str) -> dict[str, Any] | None:
    response = await client.api_raw("GET", f"/repos/{repo}")
    if response.status_code == HTTPStatus.NOT_FOUND:
        return None
    raise_for_error(response)
    return response.json()


async def gh_paths(client: GitHubClient, repo: str) -> list[str]:
    """Every file on the repository's default branch."""
    try:
        data = await client.api_json(
            "GET", f"/repos/{repo}/git/trees/HEAD", params={"recursive": 1}
        )
    except GhError as error:
        if error.status_code == HTTPStatus.CONFLICT:  # GitHub's answer for an empty repository
            return []
        raise
    if data["truncated"]:
        # A partial list would make the spoons left out look unpublished.
        raise GhError(f"{repo} is too large to list fully", status_code=HTTPStatus.OK)
    return [item["path"] for item in data["tree"] if item["type"] == "blob"]


async def gh_file(client: GitHubClient, repo: str, path: str) -> str:
    """A file's text, or nothing if it has none, as for a broken symlink or a binary."""
    owner, name = repo.split("/")
    try:
        return await file_text(owner, name, path, client=client)
    except ValueError:
        return ""

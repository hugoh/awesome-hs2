"""GitHub API access, isolated here so tests mock one place."""

from __future__ import annotations

import os
import subprocess
import sys
from functools import lru_cache
from typing import Any
from urllib.parse import quote

import httpx2

USER_AGENT = "awesome-hs2-tools (https://github.com/hugoh/awesome-hs2)"
GITHUB_API = "https://api.github.com"
SEARCH_PAGE_SIZE = 100

# Keep well under GitHub's secondary (abuse-detection) rate limit, which
# throttles bursts of concurrent requests independently of the 5000/hr quota.
MAX_CONCURRENCY = 8


class IncompleteSearchError(RuntimeError):
    """GitHub timed out a search, so repositories may be missing from its results."""


def new_client() -> httpx2.AsyncClient:
    return httpx2.AsyncClient(
        headers={"User-Agent": USER_AGENT},
        limits=httpx2.Limits(
            max_connections=MAX_CONCURRENCY, max_keepalive_connections=MAX_CONCURRENCY
        ),
        timeout=30,
        follow_redirects=True,
    )


@lru_cache(maxsize=1)
def github_token() -> str:
    """From the environment in CI, else whatever `gh` is authenticated as."""
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        return token
    result = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True)
    return result.stdout.strip()


async def _get(
    client: httpx2.AsyncClient,
    path: str,
    params: dict[str, Any] | None = None,
    accept: str = "application/vnd.github+json",
) -> httpx2.Response:
    return await client.get(
        f"{GITHUB_API}{path}",
        params=params,
        headers={"Authorization": f"Bearer {github_token()}", "Accept": accept},
    )


async def gh_search_topic(client: httpx2.AsyncClient, topic: str) -> list[dict[str, Any]]:
    repos: list[dict[str, Any]] = []
    page = 1
    while True:
        response = await _get(
            client,
            "/search/repositories",
            params={"q": f"topic:{topic}", "per_page": SEARCH_PAGE_SIZE, "page": page},
        )
        response.raise_for_status()
        data = response.json()
        if data["incomplete_results"]:
            raise IncompleteSearchError(topic)
        repos.extend(data["items"])
        if not data["items"] or len(repos) >= data["total_count"]:
            return repos
        page += 1


async def gh_repo(client: httpx2.AsyncClient, repo: str) -> dict[str, Any] | None:
    response = await _get(client, f"/repos/{repo}")
    if response.status_code == httpx2.codes.NOT_FOUND:
        return None
    response.raise_for_status()
    return response.json()


async def gh_paths(client: httpx2.AsyncClient, repo: str) -> list[str]:
    """Every file on the repository's default branch."""
    response = await _get(client, f"/repos/{repo}/git/trees/HEAD", params={"recursive": 1})
    if response.status_code == httpx2.codes.CONFLICT:  # GitHub's answer for an empty repository
        return []
    response.raise_for_status()
    data = response.json()
    if data["truncated"]:
        print(f"warning: {repo} is too large to list fully", file=sys.stderr)
    return [item["path"] for item in data["tree"] if item["type"] == "blob"]


async def gh_file(client: httpx2.AsyncClient, repo: str, path: str) -> str:
    response = await _get(
        client, f"/repos/{repo}/contents/{quote(path)}", accept="application/vnd.github.raw+json"
    )
    response.raise_for_status()
    return response.text

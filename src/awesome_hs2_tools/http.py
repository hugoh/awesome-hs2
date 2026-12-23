"""The GitHub API calls discovery makes, isolated here so tests mock one place."""

from __future__ import annotations

import base64
import sys
from http import HTTPStatus
from typing import Any
from urllib.parse import quote

from asyncgh import API_BASE, GhError, GitHubClient, error_message

SEARCH_PAGE_SIZE = 100

# Keep well under GitHub's secondary (abuse-detection) rate limit, which
# throttles bursts of concurrent requests independently of the 5000/hr quota.
MAX_CONCURRENCY = 8


class IncompleteSearchError(RuntimeError):
    """GitHub timed out a search, so repositories may be missing from its results."""


async def gh_search_topic(client: GitHubClient, topic: str) -> list[dict[str, Any]]:
    repos: list[dict[str, Any]] = []
    page = 1
    while True:
        data = await client.api_json(
            "GET",
            "/search/repositories",
            params={"q": f"topic:{topic}", "per_page": SEARCH_PAGE_SIZE, "page": page},
        )
        if data["incomplete_results"]:
            raise IncompleteSearchError(topic)
        repos.extend(data["items"])
        if not data["items"] or len(repos) >= data["total_count"]:
            return repos
        page += 1


async def gh_repo(client: GitHubClient, repo: str) -> dict[str, Any] | None:
    response = await client.api_raw("GET", f"/repos/{repo}")
    # A renamed repository redirects, which asyncgh leaves to its caller.
    location = response.headers.get("Location", "")
    if response.is_redirect and location.startswith(f"{API_BASE}/"):
        response = await client.api_raw("GET", location)
    if response.status_code == HTTPStatus.NOT_FOUND:
        return None
    if not response.is_success:
        raise GhError(error_message(response), status_code=response.status_code)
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
        print(f"warning: {repo} is too large to list fully", file=sys.stderr)
    return [item["path"] for item in data["tree"] if item["type"] == "blob"]


async def gh_file(client: GitHubClient, repo: str, path: str) -> str:
    """A file's text, or nothing if GitHub sends no content, as for a broken symlink."""
    data = await client.api_json("GET", f"/repos/{repo}/contents/{quote(path)}")
    return base64.b64decode(data.get("content", "")).decode(errors="replace")

"""Build data/catalog.json: every Spoon published under Hammerspoon 2's GitHub topics."""

from __future__ import annotations

import asyncio
import json
import sys
from collections.abc import Iterable
from http import HTTPStatus
from pathlib import Path
from typing import Any

from asyncgh import GhError, GhRateLimitError, GitHubClient

from awesome_hs2_tools.http import gh_file, gh_paths, gh_repo, gh_search_topic, parallel_map
from awesome_hs2_tools.listing import Catalog, Listed, keep_broken
from awesome_hs2_tools.manifests import SpoonLocation, clean_text, find_spoons, parse_manifest

# Hammerspoon's docs recommend hammerspoon2-spoon, but some Spoon repositories
# only carry the general topic.
TOPICS = ("hammerspoon2", "hammerspoon2-spoon")

# Each one costs a request, and running out of quota stops the whole refresh.
MAX_SPOONS_PER_REPO = 100


async def _read_spoon(client: GitHubClient, repo: str, location: SpoonLocation) -> dict[str, Any]:
    manifest_path = f"{location.path}/spoon.json" if location.path else "spoon.json"
    manifest, problems = parse_manifest(await gh_file(client, repo, manifest_path))
    directory_name = (location.path or repo).rsplit("/", 1)[-1].removesuffix(".spoon2")
    return manifest | {
        "name": manifest["name"] or clean_text(directory_name),
        "path": location.path,
        "problems": [*location.problems, *problems],
    }


async def build_catalog(
    client: GitHubClient, listed_repos: Iterable[str] = (), previous: Catalog | None = None
) -> Catalog:
    """Read every repository under TOPICS, plus listed ones that dropped their topic.

    One that GitHub fails to serve keeps its previous entry, if it had one. One that
    GitHub blocked for legal reasons doesn't: that is not an outage.
    """
    kept: Catalog = {}

    def keep_previous(name: str, error: GhError) -> None:
        # Without a status, or out of quota, the other repositories would fail too.
        if error.status_code is None or isinstance(error, GhRateLimitError):
            raise error
        print(f"warning: could not read {name}: {error}", file=sys.stderr)
        blocked = error.status_code == HTTPStatus.UNAVAILABLE_FOR_LEGAL_REASONS
        if previous and name in previous and not blocked:
            kept[name] = previous[name]

    results = await asyncio.gather(*(gh_search_topic(client, topic) for topic in TOPICS))
    repos = {repo["full_name"]: repo for found in results for repo in found}
    untagged = [name for name in listed_repos if name not in repos]

    async def find_repo(name: str) -> dict[str, Any] | None:
        try:
            return await gh_repo(client, name)
        except GhError as error:
            return keep_previous(name, error)

    for repo in await parallel_map(find_repo, untagged):
        if repo:
            repos[repo["full_name"]] = repo

    async def read_repo(name: str) -> list[dict[str, Any]]:
        try:
            locations = find_spoons(await gh_paths(client, name))
            if len(locations) > MAX_SPOONS_PER_REPO:
                print(
                    f"warning: {name} has {len(locations)} spoons,"
                    f" reading only the first {MAX_SPOONS_PER_REPO}",
                    file=sys.stderr,
                )
            spoons = [
                await _read_spoon(client, name, location)
                for location in locations[:MAX_SPOONS_PER_REPO]
            ]
        except GhError as error:
            keep_previous(name, error)
            return []
        return sorted(spoons, key=lambda s: s["name"].lower())

    names = list(repos)
    spoons_by_repo = await parallel_map(read_repo, names)
    catalog = kept | {
        name: {
            "url": repos[name]["html_url"],
            "archived": repos[name]["archived"],
            "spoons": spoons,
        }
        for name, spoons in zip(names, spoons_by_repo, strict=True)
        if spoons
    }
    return {name: catalog[name] for name in sorted(catalog, key=str.lower)}


async def refresh(path: Path, listed: Listed, previous: Catalog) -> Catalog:
    async with GitHubClient() as client:
        catalog = await build_catalog(client, listed, previous)
    catalog = keep_broken(previous, catalog, listed)
    # Encoded first, so that failing to doesn't leave the file empty.
    path.write_bytes((json.dumps(catalog, indent=2, ensure_ascii=False) + "\n").encode())
    return catalog

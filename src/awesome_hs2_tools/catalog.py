"""Build data/catalog.json: every Spoon published under Hammerspoon 2's GitHub topics."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import httpx2

from awesome_hs2_tools.http import gh_file, gh_paths, gh_repo, gh_search_topic, new_client
from awesome_hs2_tools.manifests import SpoonLocation, find_spoons, parse_manifest
from awesome_hs2_tools.progress import parallel_map

# Hammerspoon's docs recommend hammerspoon2-spoon, but some Spoon repositories
# only carry the general topic.
TOPICS = ("hammerspoon2", "hammerspoon2-spoon")

type Catalog = dict[str, dict[str, Any]]


async def _read_spoon(
    client: httpx2.AsyncClient, repo: str, location: SpoonLocation
) -> dict[str, Any]:
    manifest_path = f"{location.path}/spoon.json" if location.path else "spoon.json"
    manifest, problems = parse_manifest(await gh_file(client, repo, manifest_path))
    directory_name = (location.path or repo).rsplit("/", 1)[-1].removesuffix(".spoon2")
    return manifest | {
        "name": manifest["name"] or directory_name,
        "path": location.path,
        "problems": [*location.problems, *problems],
    }


async def build_catalog(client: httpx2.AsyncClient, listed_repos: Iterable[str] = ()) -> Catalog:
    """Read every repository under TOPICS, plus listed ones that dropped their topic."""
    results = await asyncio.gather(*(gh_search_topic(client, topic) for topic in TOPICS))
    repos = {repo["full_name"]: repo for found in results for repo in found}
    untagged = [name for name in listed_repos if name not in repos]
    for repo in await asyncio.gather(*(gh_repo(client, name) for name in untagged)):
        if repo:
            repos[repo["full_name"]] = repo

    async def read_repo(name: str) -> list[dict[str, Any]]:
        locations = find_spoons(await gh_paths(client, name))
        spoons = [await _read_spoon(client, name, location) for location in locations]
        return sorted(spoons, key=lambda s: s["name"].lower())

    names = sorted(repos, key=str.lower)
    spoons_by_repo = await parallel_map(read_repo, names, description="Reading repositories")
    return {
        name: {
            "url": repos[name]["html_url"],
            "stars": repos[name]["stargazers_count"],
            "pushed_at": repos[name]["pushed_at"],
            "archived": repos[name]["archived"],
            "spoons": spoons,
        }
        for name, spoons in zip(names, spoons_by_repo, strict=True)
        if spoons
    }


async def refresh(path: Path, listed_repos: Iterable[str]) -> Catalog:
    async with new_client() as client:
        catalog = await build_catalog(client, listed_repos)
    path.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return catalog

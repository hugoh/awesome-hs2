"""Join the curated lists (spoons.yaml, ignored.yaml) with the catalog they refer to."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any
from urllib.parse import quote

type Catalog = dict[str, dict[str, Any]]
type Listed = dict[str, dict[str, dict[str, str]]]
type Ignored = dict[str, str | dict[str, str]]

# Not every Markdown engine honours a backslash before an angle bracket or a
# tilde, so raw HTML and code fences are neutralized with entities. Underscores
# inside a word are left alone.
MARKDOWN_RE = re.compile(r"[\\`*\[\]<>]|(?<!\w)_|_(?!\w)|^~")
# What would start a heading or a list, up to where a backslash stops it.
BLOCK_RE = re.compile(r"^(?:(?=[#+-])|\d+(?=[.)](?:\s|$)))")
HTML_ENTITIES = {"<": "&lt;", ">": "&gt;", "~": "&#126;"}


class ListingError(ValueError):
    """The curated lists contradict each other or the catalog; one problem per line."""


def _find(catalog: Catalog, repo: str, name: str) -> dict[str, Any] | None:
    spoons = catalog.get(repo, {}).get("spoons", [])
    return next((s for s in spoons if s["name"] == name), None)


def _is_ignored(ignored: Ignored, repo: str, name: str) -> bool:
    entry = ignored.get(repo, {})
    return isinstance(entry, str) or name in entry


def find_mistakes(
    catalog: Catalog, listed: Listed, ignored: Ignored, categories: list[dict[str, str]]
) -> list[str]:
    """Contradictions between the curated lists, or with what is still published."""
    category_keys = {category["key"] for category in categories}
    mistakes = []
    for repo, spoons in listed.items():
        for name, curated in spoons.items():
            if _is_ignored(ignored, repo, name):
                mistakes.append(f"{repo}: {name} is both listed and ignored")
            if curated["category"] not in category_keys:
                mistakes.append(f"{repo}: {name} has unknown category {curated['category']!r}")
            published = [s for s in catalog.get(repo, {}).get("spoons", []) if s["name"] == name]
            if len(published) > 1:
                mistakes.append(f"{repo}: {name} is the name of several spoons")
            spoon = _find(catalog, repo, name)
            if spoon is None:
                mistakes.append(f"{repo}: {name} is no longer published")
            elif catalog[repo]["archived"]:
                mistakes.append(f"{repo}: {name} is archived")
            elif spoon["problems"]:
                reasons = "; ".join(spoon["problems"])
                mistakes.append(f"{repo}: {name} cannot be installed: {reasons}")
    return mistakes


def _slug(title: str) -> str:
    return re.sub(r"[^a-z0-9- ]", "", title.lower()).replace(" ", "-")


def _escape(text: str) -> str:
    """Manifests are third-party data: show their text literally."""
    escaped = MARKDOWN_RE.sub(lambda m: HTML_ENTITIES.get(m[0], f"\\{m[0]}"), text)
    return BLOCK_RE.sub(r"\g<0>\\", escaped)


def _as_sentence(text: str) -> str:
    escaped = _escape(text)
    sentence = escaped[:1].upper() + escaped[1:]
    return sentence if sentence.endswith((".", "!", "?")) else f"{sentence}."


def _entry(repo_name: str, repo: dict[str, Any], spoon: dict[str, Any], curated: dict[str, str]):
    path = spoon["path"]
    return {
        "name": spoon["name"],
        "display_name": _escape(spoon["name"]),
        "url": f"{repo['url']}/tree/HEAD/{quote(path)}" if path else repo["url"],
        "source": repo_name,
        "bundled": bool(path),
        "description": curated.get("description") or _as_sentence(spoon["description"]),
        "author": _escape(spoon["author"]),
        "minimum_hs_version": _escape(spoon["minimum_hs_version"] or ""),
        "category": curated["category"],
    }


def build_listing(
    catalog: Catalog, listed: Listed, ignored: Ignored, categories: list[dict[str, str]]
) -> list[dict[str, Any]]:
    """Return one section per category, ready to render."""
    mistakes = find_mistakes(catalog, listed, ignored, categories)
    if mistakes:
        raise ListingError("\n".join(mistakes))

    entries = [
        _entry(repo, catalog[repo], spoon, curated)
        for repo, spoons in listed.items()
        for name, curated in spoons.items()
        if (spoon := _find(catalog, repo, name))
    ]
    uses = Counter(entry["name"].lower() for entry in entries)
    for entry in entries:
        if uses[entry["name"].lower()] > 1:
            entry["display_name"] = f"{entry['source'].split('/')[0]}/{entry['display_name']}"
    entries.sort(key=lambda e: (e["name"].lower(), e["source"].lower()))

    return [
        {
            "key": category["key"],
            "title": category["title"],
            "slug": _slug(category["title"]),
            "entries": [e for e in entries if e["category"] == category["key"]],
        }
        for category in categories
    ]


def find_pending(
    catalog: Catalog, listed: Listed, ignored: Ignored
) -> list[tuple[str, dict[str, Any]]]:
    """Spoons nobody has decided on yet, including ones that can't be installed for now."""
    return [
        (repo_name, spoon)
        for repo_name, repo in catalog.items()
        if not repo["archived"]
        for spoon in repo["spoons"]
        if spoon["name"] not in listed.get(repo_name, {})
        and not _is_ignored(ignored, repo_name, spoon["name"])
    ]

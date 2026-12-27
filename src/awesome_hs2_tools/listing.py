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
# Where to break up web and email addresses, which some engines, and rumdl, turn
# into links. GitHub sees through entities and backslashes, but not a comment.
ADDRESS_RE = re.compile(r"(?<=:)(?=//)|(?<=www)(?=\.)|(?<=\S)(?=@)", re.IGNORECASE)
# What would start a heading or a list, up to where a backslash stops it.
BLOCK_RE = re.compile(r"^(?:(?=[#+-])|\d+(?=[.)](?:\s|$)))")
HTML_ENTITIES = {"<": "&lt;", ">": "&gt;", "~": "&#126;"}


class ListingError(ValueError):
    """The curated lists contradict each other or the catalog; one problem per line."""


def _find(catalog: Catalog, repo: str, name: str) -> dict[str, Any] | None:
    spoons = catalog.get(repo, {}).get("spoons", [])
    return next((s for s in spoons if s["name"] == name), None)


def find_breakage(catalog: Catalog, repo: str, name: str) -> str | None:
    """Why the author's current repository no longer offers a usable spoon, if so."""
    published = [s for s in catalog.get(repo, {}).get("spoons", []) if s["name"] == name]
    if not published:
        return "is no longer published"
    if len(published) > 1:
        return "is the name of several spoons"
    if catalog[repo]["archived"]:
        return "is archived"
    if published[0]["problems"]:
        return f"cannot be installed: {'; '.join(published[0]['problems'])}"
    return None


def keep_broken(previous: Catalog, catalog: Catalog, listed: Listed) -> Catalog:
    """Give listed spoons that broke their last good entry back, marked as broken.

    That way they stay on the list, and don't hold up the others, until someone decides.
    """
    result = dict(catalog)
    for repo, spoons in listed.items():
        for name in spoons:
            reason = find_breakage(catalog, repo, name)
            before = _find(previous, repo, name)
            if reason is None or before is None:
                continue
            if "broken" not in before and find_breakage(previous, repo, name):
                continue  # never worked, so there is no good entry to keep
            current = result.get(repo, previous[repo] | {"spoons": []})
            others = [s for s in current["spoons"] if s["name"] != name]
            kept = [*others, before | {"broken": reason}]
            result[repo] = current | {"spoons": sorted(kept, key=lambda s: s["name"].lower())}
    return {name: result[name] for name in sorted(result, key=str.lower)}


def find_broken(catalog: Catalog, listed: Listed) -> list[str]:
    """Listed spoons that `keep_broken` is holding at their last good entry."""
    return [
        f"{repo}: {name} {spoon['broken']}"
        for repo, spoons in listed.items()
        for name in spoons
        if (spoon := _find(catalog, repo, name)) and "broken" in spoon
    ]


def _is_ignored(ignored: Ignored, repo: str, name: str) -> bool:
    entry = ignored.get(repo, {})
    return isinstance(entry, str) or name in entry


def find_mistakes(
    catalog: Catalog, listed: Listed, ignored: Ignored, categories: list[dict[str, str]]
) -> list[str]:
    """Contradictions between the curated lists, or with what was ever published.

    Not the spoons that broke after they were listed: see `find_broken`.
    """
    category_keys = {category["key"] for category in categories}
    mistakes = []
    for repo, spoons in listed.items():
        if not spoons:
            mistakes.append(f"{repo}: has no spoons under it")
        for name, curated in spoons.items():
            if _is_ignored(ignored, repo, name):
                mistakes.append(f"{repo}: {name} is both listed and ignored")
            if "category" not in curated:
                mistakes.append(f"{repo}: {name} has no category")
            elif curated["category"] not in category_keys:
                mistakes.append(f"{repo}: {name} has unknown category {curated['category']!r}")
            is_kept = "broken" in (_find(catalog, repo, name) or {})
            if not is_kept and (reason := find_breakage(catalog, repo, name)):
                mistakes.append(f"{repo}: {name} {reason}")
    return mistakes


def _slug(title: str) -> str:
    return re.sub(r"[^a-z0-9- ]", "", title.lower()).replace(" ", "-")


def _escape(text: str) -> str:
    """Manifests are third-party data: show their text literally."""
    escaped = MARKDOWN_RE.sub(lambda m: HTML_ENTITIES.get(m[0], f"\\{m[0]}"), text)
    return ADDRESS_RE.sub("<!-- -->", BLOCK_RE.sub(r"\g<0>\\", escaped))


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

    def owner_and_name(entry: dict[str, Any]) -> tuple[str, str]:
        return entry["source"].split("/")[0], entry["name"].lower()

    uses = Counter(entry["name"].lower() for entry in entries)
    owner_uses = Counter(map(owner_and_name, entries))
    for entry in entries:
        if uses[entry["name"].lower()] > 1:
            owner = owner_and_name(entry)[0]
            prefix = entry["source"] if owner_uses[owner_and_name(entry)] > 1 else owner
            entry["display_name"] = f"{prefix}/{entry['display_name']}"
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
        if "broken" not in spoon  # taken off the list since: the next refresh drops it
        and spoon["name"] not in listed.get(repo_name, {})
        and not _is_ignored(ignored, repo_name, spoon["name"])
    ]

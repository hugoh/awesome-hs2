"""Report what a catalog refresh found that needs a decision."""

from __future__ import annotations

from typing import Any

from awesome_hs2_tools.listing import (
    Catalog,
    Ignored,
    Listed,
    find_broken,
    find_mistakes,
    find_pending,
)

# GitHub refuses an issue body over 65,536 characters.
MAX_REPORT = 60_000
CUT_NOTE = "\n\nThe rest was left out: run `mise run discover`, then `mise run pending`."


def _code(text: str) -> str:
    """Show third-party text literally: no links, and no notifying whoever it @mentions."""
    return f"`{text.replace('`', "'")}`"


def _pending_line(catalog: Catalog, repo: str, spoon: dict[str, Any]) -> str:
    line = f"- [{repo}]({catalog[repo]['url']}) {_code(spoon['name'])}"
    if spoon["description"]:
        line += f": {_code(spoon['description'])}"
    if spoon["problems"]:
        line += f" ({'; '.join(spoon['problems'])})"
    return line


def _key(repo: str, spoon: dict[str, Any]) -> tuple[str, str, bool]:
    """Includes whether it can be installed, so that a spoon counts as new once fixed."""
    return repo, spoon["name"], bool(spoon["problems"])


def _keys(catalog: Catalog) -> set[tuple[str, str, bool]]:
    return {_key(repo, spoon) for repo, r in catalog.items() for spoon in r["spoons"]}


def _count(number: int, what: str) -> str:
    return f"{number} {what.format(s='' if number == 1 else 's')}"


def summarize(
    previous: Catalog, catalog: Catalog, listed: Listed, ignored: Ignored
) -> dict[str, str]:
    """What the workflow acts on. Only counts and flags: no third-party text."""
    known = _keys(previous)
    pending = find_pending(catalog, listed, ignored)
    new = [spoon for repo, spoon in pending if _key(repo, spoon) not in known]
    uninstallable = [spoon for spoon in new if spoon["problems"]]
    counts = {
        "new Spoon{s}": len(new) - len(uninstallable),
        "new Spoon{s} that can't be installed yet": len(uninstallable),
        "listed Spoon{s} broke": len(
            set(find_broken(catalog, listed)) - set(find_broken(previous, listed))
        ),
    }

    def authors(source: Catalog) -> dict[tuple[str, str], str]:
        return {
            (repo, spoon["name"]): spoon.get("author", "")
            for repo, r in source.items()
            for spoon in r["spoons"]
            if spoon["name"] in listed.get(repo, {})
        }

    before, after = authors(previous), authors(catalog)
    authors_changed = any(before[key] != after[key] for key in before.keys() & after.keys())
    return {
        "news": ", ".join(_count(number, what) for what, number in counts.items() if number),
        "uninstallable": str(sum(bool(spoon["problems"]) for _, spoon in pending)),
        "authors_changed": str(authors_changed).lower(),
    }


def render_report(
    previous: Catalog,
    catalog: Catalog,
    listed: Listed,
    ignored: Ignored,
    categories: list[dict[str, str]],
) -> str:
    """Return a Markdown report, or an empty string if nobody needs to act."""
    known = _keys(previous)
    pending = find_pending(catalog, listed, ignored)
    installable = [(repo, spoon) for repo, spoon in pending if not spoon["problems"]]
    broken = [(repo, spoon) for repo, spoon in pending if spoon["problems"]]

    def is_new(item: tuple[str, dict[str, Any]]) -> bool:
        return _key(*item) not in known

    to_fix = [
        *find_mistakes(catalog, listed, ignored, categories),
        *find_broken(catalog, listed),
    ]
    if not to_fix and not installable and not any(map(is_new, broken)):
        return ""

    def lines(items: list[tuple[str, dict[str, Any]]]) -> list[str]:
        return [_pending_line(catalog, repo, spoon) for repo, spoon in items]

    sections = {
        "Fix the list": [f"- {_code(mistake)}" for mistake in to_fix],
        "New": lines([item for item in installable if is_new(item)]),
        "Still pending": lines([item for item in installable if not is_new(item)]),
        "Can't be installed yet": lines(broken),
    }
    report = "\n\n".join(
        f"## {title}\n\n" + "\n".join(body) for title, body in sections.items() if body
    )
    if len(report) <= MAX_REPORT:
        return report
    cut = report.rfind("\n", 0, MAX_REPORT - len(CUT_NOTE))
    return report[:cut].rstrip() + CUT_NOTE

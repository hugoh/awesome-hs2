"""Report what a catalog refresh found that needs a decision."""

from __future__ import annotations

from typing import Any

from awesome_hs2_tools.listing import Catalog, Ignored, Listed, find_mistakes, find_pending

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


def render_report(
    previous: Catalog,
    catalog: Catalog,
    listed: Listed,
    ignored: Ignored,
    categories: list[dict[str, str]],
) -> str:
    """Return a Markdown report, or an empty string if nobody needs to act."""
    known = {(repo, spoon["name"]) for repo, r in previous.items() for spoon in r["spoons"]}
    pending = find_pending(catalog, listed, ignored)
    installable = [(repo, spoon) for repo, spoon in pending if not spoon["problems"]]
    broken = [(repo, spoon) for repo, spoon in pending if spoon["problems"]]

    def is_new(item: tuple[str, dict[str, Any]]) -> bool:
        return (item[0], item[1]["name"]) not in known

    mistakes = find_mistakes(catalog, listed, ignored, categories)
    if not mistakes and not installable and not any(map(is_new, broken)):
        return ""

    def lines(items: list[tuple[str, dict[str, Any]]]) -> list[str]:
        return [_pending_line(catalog, repo, spoon) for repo, spoon in items]

    sections = {
        "Fix the list": [f"- {_code(mistake)}" for mistake in mistakes],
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

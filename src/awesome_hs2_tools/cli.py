from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from awesome_hs2_tools.catalog import refresh
from awesome_hs2_tools.discover import render_report, summarize
from awesome_hs2_tools.generate import generate, is_current
from awesome_hs2_tools.listing import ListingError, find_pending
from awesome_hs2_tools.project import DEFAULT_ROOT, Project
from awesome_hs2_tools.site import write_pages


def _discover(project: Project, github_output: Path | None = None) -> int:
    previous, listed, ignored = project.catalog(), project.listed(), project.ignored()
    catalog = asyncio.run(refresh(project.catalog_path, listed, previous))
    report = render_report(previous, catalog, listed, ignored, project.categories())
    if report:
        print(report)
    if github_output:
        summary = summarize(previous, catalog, listed, ignored)
        with github_output.open("a", encoding="utf-8") as output:
            output.writelines(f"{key}={value}\n" for key, value in summary.items())
    return 0


def _pending(project: Project) -> int:
    for repo, spoon in find_pending(project.catalog(), project.listed(), project.ignored()):
        problems = f" [{'; '.join(spoon['problems'])}]" if spoon["problems"] else ""
        print(f"{repo}: {spoon['name']} - {spoon['description']}{problems}")
    return 0


def _generate(project: Project) -> int:
    generate(project)
    return 0


def _check(project: Project) -> int:
    if is_current(project):
        return 0
    print("README.md is out of date: run `mise run generate`.", file=sys.stderr)
    return 1


def _site(project: Project) -> int:
    write_pages(project)
    return 0


COMMANDS = {
    "discover": (_discover, "Refresh the catalog, and report what needs a decision"),
    "pending": (_pending, "Print spoons that are neither listed nor ignored"),
    "generate": (_generate, "Render README.md"),
    "site": (_site, "Write the site's Markdown pages to build/docs"),
    "check": (_check, "Fail if README.md is out of date"),
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="awesome-hs2")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name, (_, description) in COMMANDS.items():
        subparser = subparsers.add_parser(name, help=description)
        if name == "discover":
            subparser.add_argument(
                "--github-output", type=Path, help="also append a summary, as GitHub step outputs"
            )
    options = vars(parser.parse_args(argv))
    root = options.pop("root")
    run, _ = COMMANDS[options.pop("command")]
    try:
        return run(Project(root), **options)
    except ListingError as error:
        print(error, file=sys.stderr)
        return 1

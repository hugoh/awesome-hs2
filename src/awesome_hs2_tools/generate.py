"""Render README.md from the curated lists and the catalog."""

from __future__ import annotations

import re
import subprocess
from datetime import date
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from awesome_hs2_tools.listing import build_listing
from awesome_hs2_tools.project import Project

UPDATED_RE = re.compile(r"^Last updated: (\d{4}-\d{2}-\d{2})$", re.MULTILINE)

env = Environment(
    loader=FileSystemLoader(Path(__file__).resolve().parent / "templates"),
    line_statement_prefix="%",
    undefined=StrictUndefined,
    keep_trailing_newline=True,
)


def format_markdown(content: str) -> str:
    """Normalize spacing with the linter that also checks the README."""
    result = subprocess.run(
        ["rumdl", "fmt", "--stdin", "--silent", "--stdin-filename", "README.md"],
        input=content,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def render(sections: list[dict[str, Any]], updated: str) -> str:
    template = env.get_template("readme.md.j2")
    return format_markdown(template.render(sections=sections, updated=updated))


def load_sections(project: Project) -> list[dict[str, Any]]:
    return build_listing(
        project.catalog(), project.listed(), project.ignored(), project.categories()
    )


def _read_readme(project: Project) -> str:
    readme = project.readme_path
    return readme.read_text(encoding="utf-8") if readme.exists() else ""


def last_updated(project: Project) -> str | None:
    """The date the README's content last changed, which only the README records."""
    match = UPDATED_RE.search(_read_readme(project))
    return match[1] if match else None


def generate(project: Project, today: str | None = None) -> None:
    """Write the README, with a new date only if something else in it changed."""
    if not is_current(project):
        content = render(load_sections(project), today or date.today().isoformat())
        project.readme_path.write_text(content, encoding="utf-8")


def is_current(project: Project) -> bool:
    expected = render(load_sections(project), last_updated(project) or "")
    return _read_readme(project) == expected

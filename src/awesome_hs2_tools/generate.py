"""Render README.md from the curated lists and the catalog."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from awesome_hs2_tools.listing import build_listing
from awesome_hs2_tools.project import Project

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


def render(sections: list[dict[str, Any]]) -> str:
    return format_markdown(env.get_template("readme.md.j2").render(sections=sections))


def load_sections(project: Project) -> list[dict[str, Any]]:
    return build_listing(
        project.catalog(), project.listed(), project.ignored(), project.categories()
    )


def render_project(project: Project) -> str:
    return render(load_sections(project))


def generate(project: Project) -> None:
    project.readme_path.write_text(render_project(project), encoding="utf-8")


def is_current(project: Project) -> bool:
    readme = project.readme_path
    actual = readme.read_text(encoding="utf-8") if readme.exists() else ""
    return actual == render_project(project)

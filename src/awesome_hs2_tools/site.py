"""Write the Markdown pages Zensical builds the site from: a home page, and one per category."""

from __future__ import annotations

import shutil
from typing import Any

from awesome_hs2_tools.generate import env, format_markdown, last_updated, load_sections
from awesome_hs2_tools.project import Project


def render_pages(sections: list[dict[str, Any]], updated: str | None = None) -> dict[str, str]:
    category = env.get_template("site_category.md.j2")
    pages = {f"{s['key']}.md": category.render(section=s) for s in sections}
    home = env.get_template("site_home.md.j2")
    pages["index.md"] = home.render(sections=sections, updated=updated)
    return {name: format_markdown(content) for name, content in pages.items()}


def write_pages(project: Project) -> None:
    pages = render_pages(load_sections(project), last_updated(project))
    output = project.root / "build" / "docs"
    shutil.rmtree(output, ignore_errors=True)
    output.mkdir(parents=True)
    for name, content in pages.items():
        (output / name).write_text(content, encoding="utf-8")

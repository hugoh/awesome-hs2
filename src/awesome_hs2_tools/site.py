"""Write the Markdown pages Zensical builds the site from: a home page, and one per category."""

from __future__ import annotations

import json
import shutil
from typing import Any

from awesome_hs2_tools.generate import env, format_markdown
from awesome_hs2_tools.listing import build_listing
from awesome_hs2_tools.project import Project

env.filters["js_string"] = lambda text: json.dumps(text, ensure_ascii=False)


def render_pages(sections: list[dict[str, Any]]) -> dict[str, str]:
    category = env.get_template("site_category.md.j2")
    pages = {f"{s['key']}.md": category.render(section=s) for s in sections}
    pages["index.md"] = env.get_template("site_home.md.j2").render(sections=sections)
    return {name: format_markdown(content) for name, content in pages.items()}


def write_pages(project: Project) -> None:
    pages = render_pages(
        build_listing(project.catalog(), project.listed(), project.ignored(), project.categories())
    )
    output = project.root / "build" / "docs"
    shutil.rmtree(output, ignore_errors=True)
    output.mkdir(parents=True)
    for name, content in pages.items():
        (output / name).write_text(content, encoding="utf-8")

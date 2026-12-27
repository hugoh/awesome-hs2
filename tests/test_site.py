import tomllib
from html import unescape

import pytest
import yaml
from markdown import markdown

from awesome_hs2_tools.cli import main
from awesome_hs2_tools.generate import generate
from awesome_hs2_tools.listing import build_listing
from awesome_hs2_tools.project import DEFAULT_ROOT, Project
from awesome_hs2_tools.site import render_pages

NOTICE = "Spoons are listed, not reviewed: read the code before you install one."
HOSTILE = '<img src=x onerror="alert(1)"> [x](javascript:alert(1)) *b* `c`'


def _pages(name="A", **overrides):
    spoon = {
        "name": name,
        "path": "A.spoon2",
        "author": "Jane",
        "description": "Does it",
        "problems": [],
    } | overrides
    repo = {"url": "https://github.com/x/all", "archived": False, "spoons": [spoon]}
    listed = {"x/all": {name: {"category": "text"}}}
    categories = [
        {"key": "text", "title": "Clipboard & Text"},
        {"key": "empty", "title": "Nothing"},
    ]
    return render_pages(build_listing({"x/all": repo}, listed, {}, categories))


def test_writes_a_home_page_linking_to_each_category():
    pages = _pages()
    assert set(pages) == {"index.md", "text.md", "empty.md"}
    assert "- [Clipboard & Text](text.md) (1)\n\n## Installing" in pages["index.md"]
    assert "Each Spoon's page has its install instructions." in pages["index.md"]


def test_a_category_page_links_to_the_spoon_and_shows_its_details():
    page = _pages()["text.md"]
    assert page.startswith(f"# Clipboard & Text\n\n{NOTICE}\n\n## A\n\nDoes it.\n")
    assert "[x/all](https://github.com/x/all/tree/HEAD/A.spoon2)" in page
    assert "by Jane" in page


def test_an_empty_category_has_a_page_for_the_navigation_but_no_link_from_the_home_page():
    pages = _pages()
    assert pages["empty.md"] == "# Nothing\n\nNo Spoons here yet.\n"
    assert "empty.md" not in pages["index.md"]


def test_leaves_installing_to_each_spoons_own_instructions():
    assert not [page for page in _pages().values() if "hs.spoons.use(" in page]


def test_leaves_out_an_unknown_author():
    page = _pages(author="")["text.md"]
    assert "by " not in page


@pytest.mark.parametrize("field", ["author", "description", "name"])
def test_manifest_text_cannot_inject_markup(field):
    html = markdown(_pages(**{field: HOSTILE})["text.md"], extensions=["fenced_code"])
    assert "<img" not in html
    assert 'href="javascript' not in html
    assert "<em>" not in html


@pytest.mark.parametrize(
    "text", ["~~~ x", "# x", "#x", "- x", "+ x", "1. x", "1) x", "- - -", "---", "> x", "* x"]
)
def test_a_description_cannot_start_a_block(text):
    html = markdown(_pages(description=text)["text.md"], extensions=["fenced_code"])
    assert f"<p>{text}.</p>" in unescape(html)


def test_an_address_in_a_description_does_not_become_a_link():
    page = _pages(description="See https://evil.example, www.evil.example, me@x.org")["text.md"]
    assert markdown(page).count("<a ") == 1  # the link to the Spoon


def test_command_replaces_previously_generated_pages(project):
    stale = project / "build/docs/old.md"
    stale.parent.mkdir(parents=True)
    stale.write_text("old")
    assert main(["--root", str(project), "site"]) == 0
    assert {p.name for p in stale.parent.iterdir()} == {"index.md", "text.md"}


def test_the_home_page_shows_the_date_recorded_in_the_readme(project):
    generate(Project(project), today="2026-01-02")
    assert main(["--root", str(project), "site"]) == 0
    home = (project / "build/docs/index.md").read_text()
    assert "\n\nLast updated: 2026-01-02\n\n## Browse" in home


def test_navigation_matches_the_categories():
    config = tomllib.loads((DEFAULT_ROOT / "zensical.toml").read_text())
    categories = yaml.safe_load((DEFAULT_ROOT / "data/categories.yaml").read_text())
    assert config["project"]["nav"] == [
        {"Home": "index.md"},
        *({c["title"]: f"{c['key']}.md"} for c in categories),
    ]

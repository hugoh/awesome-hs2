import pytest

from awesome_hs2_tools.cli import main
from awesome_hs2_tools.generate import generate, render
from awesome_hs2_tools.project import Project


def _entry(name, **overrides):
    return {
        "name": name,
        "display_name": name,
        "url": f"https://github.com/x/{name}",
        "source": f"x/{name}",
        "bundled": False,
        "description": "Does it.",
    } | overrides


def test_renders_a_linked_table_of_contents_and_entries():
    readme = render(
        [
            {
                "title": "Clipboard & Text",
                "slug": "clipboard--text",
                "entries": [_entry("A"), _entry("B", bundled=True, source="x/all")],
            }
        ],
        "2026-01-02",
    )
    assert "\n\nLast updated: 2026-01-02\n\n## Contents" in readme
    assert "- [Clipboard & Text](#clipboard--text)\n" in readme
    assert "## Clipboard & Text\n\n- [A](https://github.com/x/A) - Does it.\n" in readme
    assert "- [B](https://github.com/x/B) - Does it. From `x/all`.\n" in readme


def test_leaves_out_empty_categories():
    text = {"title": "Text", "slug": "text", "entries": [_entry("A")]}
    empty = {"title": "Empty", "slug": "empty", "entries": []}
    assert "Empty" not in render([text, empty], "2026-01-02")


def _run(project, command):
    return main(["--root", str(project), command])


def test_check_fails_until_the_readme_is_generated(project, capsys):
    assert _run(project, "check") == 1
    assert "mise run generate" in capsys.readouterr().err
    assert _run(project, "generate") == 0
    assert _run(project, "check") == 0


def test_a_listing_mistake_is_reported_without_a_traceback(project, capsys):
    (project / "data/spoons.yaml").write_text("x/a:\n  Gone: {category: text}\n")
    assert _run(project, "generate") == 1
    assert "Gone is no longer published" in capsys.readouterr().err
    assert not (project / "README.md").exists()


def test_pending_prints_spoons_awaiting_triage(project, capsys):
    assert _run(project, "pending") == 0
    assert capsys.readouterr().out == "x/a: New - Does it\n"


@pytest.mark.parametrize(
    ("spoons", "message"),
    [
        ("x/a:\n", "x/a: has no spoons under it"),
        ("x/a:\n  A:\n", "x/a: A has no category"),
        ("x/a:\n  A: {description: Hi}\n", "x/a: A has no category"),
    ],
)
def test_an_incomplete_entry_is_reported_without_a_traceback(project, capsys, spoons, message):
    (project / "data/spoons.yaml").write_text(spoons)
    assert _run(project, "generate") == 1
    assert capsys.readouterr().err == f"{message}\n"


def test_the_date_moves_only_when_the_list_changes(project):
    readme = project / "README.md"
    generate(Project(project), today="2026-01-02")
    generate(Project(project), today="2026-02-03")
    assert "Last updated: 2026-01-02\n" in readme.read_text()
    (project / "data/spoons.yaml").write_text("x/a:\n  New: {category: text}\n")
    generate(Project(project), today="2026-02-03")
    assert "Last updated: 2026-02-03\n" in readme.read_text()


def test_check_accepts_a_date_in_the_past_but_not_a_missing_one(project):
    readme = project / "README.md"
    generate(Project(project), today="2026-01-02")
    assert _run(project, "check") == 0
    readme.write_text(readme.read_text().replace("Last updated: 2026-01-02\n", ""))
    assert _run(project, "check") == 1

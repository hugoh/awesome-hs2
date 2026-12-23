import json

import pytest

from awesome_hs2_tools.cli import main
from awesome_hs2_tools.generate import render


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
        ]
    )
    assert "- [Clipboard & Text](#clipboard--text)\n" in readme
    assert "## Clipboard & Text\n\n- [A](https://github.com/x/A) - Does it.\n" in readme
    assert "- [B](https://github.com/x/B) - Does it. From `x/all`.\n" in readme


@pytest.fixture
def project(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    spoon = {
        "name": "A",
        "path": "",
        "author": "Jane",
        "version": "1",
        "description": "Does it",
        "minimum_hs_version": None,
        "problems": [],
    }
    repo = {"url": "https://github.com/x/a", "stars": 0, "pushed_at": "", "archived": False}
    catalog = {"x/a": repo | {"spoons": [spoon, spoon | {"name": "New"}]}}
    (data / "catalog.json").write_text(json.dumps(catalog))
    (data / "categories.yaml").write_text("- key: text\n  title: Text\n")
    (data / "spoons.yaml").write_text("x/a:\n  A: {category: text}\n")
    (data / "ignored.yaml").write_text("")
    return tmp_path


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

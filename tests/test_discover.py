import json

import pytest

from awesome_hs2_tools import cli
from awesome_hs2_tools.cli import main
from awesome_hs2_tools.discover import MAX_REPORT, render_report, summarize

CATEGORIES = [{"key": "text", "title": "Text"}]
LISTED = {"x/a": {"Listed": {"category": "text"}}}


def _catalog(*names, repo="x/a", **overrides):
    spoons = [
        {"name": n, "path": "", "description": f"Does {n}", "problems": []} | overrides
        for n in names
    ]
    return {repo: {"url": f"https://github.com/{repo}", "archived": False, "spoons": spoons}}


def _report(previous, current, listed=LISTED):
    return render_report(previous, current, listed, {}, CATEGORIES)


def test_nothing_to_do_is_an_empty_report():
    catalog = _catalog("Listed")
    assert _report(catalog, catalog) == ""


def test_separates_new_spoons_from_those_seen_before():
    report = _report(_catalog("Listed", "Old"), _catalog("Listed", "Old", "New"))
    new, pending = report.split("## Still pending")
    assert "- [x/a](https://github.com/x/a) `New`: `Does New`" in new
    assert "Old" not in new
    assert "`Old`" in pending


def test_reports_listed_spoons_that_broke():
    report = _report(_catalog("Listed"), _catalog("Other", repo="x/b"))
    assert "## Fix the list\n\n- `x/a: Listed is no longer published`" in report


def test_keeps_reporting_a_listed_spoon_that_broke():
    broken = _catalog("Listed", broken="is archived")
    assert "## Fix the list\n\n- `x/a: Listed is archived`" in _report(broken, broken)


def _summary(previous, current):
    return summarize(previous, current, LISTED, {})


def test_summarizes_only_what_changed_since_the_last_run():
    before = _catalog("Listed", "Old")
    after = _catalog("Listed", broken="is archived")
    after["x/a"]["spoons"] += _catalog("Old", "New", "Newer")["x/a"]["spoons"]
    after |= _catalog("Bad", repo="x/b", problems=["init.js is missing"])
    assert _summary(before, after)["news"] == (
        "2 new Spoons, 1 new Spoon that can't be installed yet, 1 listed Spoon broke"
    )
    assert _summary(after, after)["news"] == ""


def test_summary_counts_the_spoons_that_cannot_be_installed():
    catalog = _catalog("Bad", "Worse", repo="x/b", problems=["init.js is missing"])
    assert _summary(catalog, catalog)["uninstallable"] == "2"


def test_summary_tells_when_a_listed_spoon_changed_author():
    before = _catalog("Listed", "Other", author="Jane")
    after = _catalog("Listed", author="Eve")
    unlisted = _catalog("Listed", author="Jane")
    unlisted["x/a"]["spoons"] += _catalog("Other", author="Eve")["x/a"]["spoons"]
    assert _summary(before, after)["authors_changed"] == "true"
    assert _summary(before, unlisted)["authors_changed"] == "false"


def test_uninstallable_spoons_alone_do_not_ask_for_attention_again():
    broken = _catalog("Bad", repo="x/b", problems=["init.js is missing"])
    catalog = _catalog("Listed") | broken
    assert _report(catalog, catalog) == ""
    report = _report(_catalog("Listed"), catalog)
    assert "## Can't be installed yet" in report
    assert "`Bad`: `Does Bad` (init.js is missing)" in report


@pytest.mark.parametrize("field", ["name", "description"])
def test_third_party_text_cannot_mention_people_or_break_out_of_its_code_span(field):
    catalog = _catalog("New", repo="x/b", **{field: "` @someone [x](http://evil) `"})
    report = _report({}, catalog, listed={})
    assert "`' @someone [x](http://evil) '`" in report


def test_command_refreshes_the_catalog_and_prints_the_report(project, monkeypatch, capsys):
    current = _catalog("A", "New", "Newer", repo="x/a")

    async def refresh(path, listed_repos, _previous):
        assert list(listed_repos) == ["x/a"]
        path.write_text(json.dumps(current))
        return current

    monkeypatch.setattr(cli, "refresh", refresh)
    assert main(["--root", str(project), "discover"]) == 0
    out = capsys.readouterr().out
    assert "## New\n\n- [x/a](https://github.com/x/a) `Newer`" in out
    assert "## Still pending\n\n- [x/a](https://github.com/x/a) `New`" in out


def test_command_prints_nothing_when_there_is_nothing_to_do(project, monkeypatch, capsys):
    async def refresh(_path, _listed_repos, _previous):
        return _catalog("A", repo="x/a")

    monkeypatch.setattr(cli, "refresh", refresh)
    assert main(["--root", str(project), "discover"]) == 0
    assert capsys.readouterr().out == ""


def test_a_long_report_is_cut_between_lines_to_fit_in_an_issue():
    report = _report({}, _catalog(*(f"Spoon{i}" for i in range(5_000)), repo="x/b"))
    assert len(report) <= MAX_REPORT
    assert report.startswith("## Fix the list")
    *lines, blank, note = report.splitlines()
    assert lines[-1].endswith("`")
    assert (blank, note) == (
        "",
        "The rest was left out: run `mise run discover`, then `mise run pending`.",
    )


def test_command_appends_the_summary_for_the_workflow(project, monkeypatch, tmp_path):
    async def refresh(_path, _listed, _previous):
        return _catalog("A", "New", "Newer", repo="x/a", author="Jane")

    monkeypatch.setattr(cli, "refresh", refresh)
    output = tmp_path / "output"
    output.write_text("earlier=1\n")
    args = ["--root", str(project), "discover", "--github-output", str(output)]
    assert main(args) == 0
    assert output.read_text().splitlines() == [
        "earlier=1",
        "news=1 new Spoon",
        "uninstallable=0",
        "authors_changed=false",
    ]


def test_a_spoon_that_can_now_be_installed_is_new_again():
    before = _catalog("Fixed", repo="x/b", problems=["init.js is missing"])
    after = _catalog("Fixed", repo="x/b")
    assert summarize(before, after, {}, {})["news"] == "1 new Spoon"
    assert "## New\n\n- [x/b]" in _report(before, after, listed={})

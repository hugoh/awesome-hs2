import json

import pytest
from asyncgh import GhError, GhRateLimitError

from awesome_hs2_tools import catalog
from awesome_hs2_tools.cli import main


def _repo(full_name, **overrides):
    return {
        "full_name": full_name,
        "html_url": f"https://github.com/{full_name}",
        "archived": False,
    } | overrides


def _manifest(name):
    return json.dumps({"name": name, "author": "Jane", "version": "1.0.0", "description": "Foo."})


@pytest.fixture
def github(monkeypatch):
    topics = {
        "hammerspoon2": [_repo("x/bundle"), _repo("x/tools")],
        "hammerspoon2-spoon": [_repo("x/bundle"), _repo("A/One.spoon2", archived=True)],
    }
    files = {
        "x/bundle": {
            "Zed.spoon2/spoon.json": _manifest("Zed"),
            "Zed.spoon2/init.js": "",
            "Spoons/Alpha/spoon.json": "{broken",
            "Spoons/Alpha/init.js": "",
        },
        "x/tools": {"index.js": ""},
        "A/One.spoon2": {"spoon.json": _manifest("One"), "init.js": ""},
    }

    async def search(_client, topic):
        return topics[topic]

    async def paths(_client, repo):
        return list(files[repo])

    async def file(_client, repo, path):
        return files[repo][path]

    async def deleted(_client, _repo):
        return None

    monkeypatch.setattr(catalog, "gh_search_topic", search)
    monkeypatch.setattr(catalog, "gh_repo", deleted)
    monkeypatch.setattr(catalog, "gh_paths", paths)
    monkeypatch.setattr(catalog, "gh_file", file)
    return files


async def test_builds_one_sorted_catalog_from_both_topics(github, client):
    result = await catalog.build_catalog(client)

    assert list(result) == ["A/One.spoon2", "x/bundle"]
    assert result["A/One.spoon2"] == {
        "url": "https://github.com/A/One.spoon2",
        "archived": True,
        "spoons": [
            {
                "name": "One",
                "path": "",
                "author": "Jane",
                "description": "Foo.",
                "problems": [],
            }
        ],
    }
    assert [s["name"] for s in result["x/bundle"]["spoons"]] == ["Alpha", "Zed"]


async def test_a_broken_manifest_is_named_after_its_directory_and_flagged(github, client):
    alpha = (await catalog.build_catalog(client))["x/bundle"]["spoons"][0]
    assert alpha["name"] == "Alpha"
    assert alpha["problems"] == [
        "directory name does not end in .spoon2",
        "spoon.json is not a JSON object",
    ]


async def test_a_failed_fetch_leaves_the_existing_catalog_untouched(github, monkeypatch, tmp_path):
    async def fail(*_):
        raise GhError("down")

    monkeypatch.setattr(catalog, "gh_paths", fail)
    path = tmp_path / "catalog.json"
    path.write_text("{}")
    with pytest.raises(GhError):
        await catalog.refresh(path, {}, {})
    assert path.read_text() == "{}"


def _failing(real, repo, error):
    """Fail for one repository, and answer as usual for the others."""

    async def fetch(client, name, *args):
        if name == repo:
            raise error
        return await real(client, name, *args)

    return fetch


@pytest.mark.parametrize("function", ["gh_paths", "gh_file"])
async def test_a_repo_that_cannot_be_read_is_skipped(github, monkeypatch, client, capsys, function):
    error = GhError("blocked", status_code=451)
    monkeypatch.setattr(catalog, function, _failing(getattr(catalog, function), "x/bundle", error))
    assert list(await catalog.build_catalog(client)) == ["A/One.spoon2"]
    assert "could not read x/bundle: blocked" in capsys.readouterr().err


async def test_a_repo_that_cannot_be_read_keeps_its_previous_entry(github, monkeypatch, tmp_path):
    error = GhError("oops", status_code=500)
    monkeypatch.setattr(catalog, "gh_paths", _failing(catalog.gh_paths, "x/bundle", error))
    monkeypatch.setattr(catalog, "gh_repo", _failing(None, "x/untagged", error))
    previous = {
        name: {"url": f"https://github.com/{name}", "archived": False, "spoons": [{"name": "Old"}]}
        for name in ("x/untagged", "x/bundle", "x/unrelated")
    }
    path = tmp_path / "catalog.json"
    result = await catalog.refresh(path, {"x/untagged": {}}, previous)
    assert list(result) == ["A/One.spoon2", "x/bundle", "x/untagged"]
    assert result["x/bundle"] == previous["x/bundle"]
    assert result["x/untagged"] == previous["x/untagged"]


async def test_running_out_of_rate_limit_stops_the_sweep(github, monkeypatch, client):
    error = GhRateLimitError("limit", status_code=403)
    monkeypatch.setattr(catalog, "gh_paths", _failing(catalog.gh_paths, "x/bundle", error))
    with pytest.raises(GhRateLimitError):
        await catalog.build_catalog(client)


async def test_a_catalog_that_cannot_be_encoded_leaves_the_existing_one_untouched(github, tmp_path):
    github["x/bundle"] = {"\ud800.spoon2/spoon.json": _manifest("Zed")}
    path = tmp_path / "catalog.json"
    path.write_text("{}")
    with pytest.raises(UnicodeEncodeError):
        await catalog.refresh(path, {}, {})
    assert path.read_text() == "{}"


async def test_includes_listed_repos_that_lost_their_topic(github, monkeypatch, client):
    async def repo(_client, name):
        return {"x/untagged": _repo("x/untagged")}.get(name)

    monkeypatch.setattr(catalog, "gh_repo", repo)
    github["x/untagged"] = {"spoon.json": _manifest("U"), "init.js": ""}
    result = await catalog.build_catalog(client, ["x/untagged", "x/deleted", "x/bundle"])
    assert list(result) == ["A/One.spoon2", "x/bundle", "x/untagged"]


def test_cli_writes_the_catalog(github, project):
    (project / "data/spoons.yaml").write_text("x/bundle:\n  Zed: {category: text}\n")
    assert main(["--root", str(project), "discover"]) == 0
    written = json.loads((project / "data/catalog.json").read_text())
    assert list(written) == ["A/One.spoon2", "x/bundle"]


LISTED = {"x/bundle": {"Zed": {"category": "text"}}}


async def _refresh_twice(github, tmp_path, break_it, listed=LISTED):
    """Refresh, let the author break something, then refresh again."""
    path = tmp_path / "catalog.json"
    before = await catalog.refresh(path, listed, {})
    break_it(github["x/bundle"])
    return before, await catalog.refresh(path, listed, before)


def _spoon(result, repo="x/bundle", name="Zed"):
    [spoon] = [s for s in result[repo]["spoons"] if s["name"] == name]
    return spoon


@pytest.mark.parametrize(
    ("break_it", "reason"),
    [
        (lambda f: f.pop("Zed.spoon2/init.js"), "cannot be installed: init.js is missing"),
        (lambda f: f.pop("Zed.spoon2/spoon.json"), "is no longer published"),
        (lambda f: f.clear(), "is no longer published"),
        (
            lambda f: f.update({"B.spoon2/spoon.json": _manifest("Zed"), "B.spoon2/init.js": ""}),
            "is the name of several spoons",
        ),
    ],
)
async def test_a_listed_spoon_that_broke_keeps_its_last_good_entry(
    github, tmp_path, break_it, reason
):
    before, after = await _refresh_twice(github, tmp_path, break_it)
    assert _spoon(after) == _spoon(before) | {"broken": reason}


async def test_a_listed_spoon_stays_broken_until_it_is_fixed(github, tmp_path):
    before, broken = await _refresh_twice(github, tmp_path, lambda f: f.pop("Zed.spoon2/init.js"))
    path = tmp_path / "catalog.json"
    still_broken = await catalog.refresh(path, LISTED, broken)
    assert _spoon(still_broken)["broken"]
    github["x/bundle"]["Zed.spoon2/init.js"] = ""
    assert _spoon(await catalog.refresh(path, LISTED, still_broken)) == _spoon(before)


async def test_a_listed_spoon_whose_repo_was_archived_is_flagged(github, tmp_path):
    path = tmp_path / "catalog.json"
    listed = {"A/One.spoon2": {"One": {"category": "text"}}}
    result = await catalog.refresh(path, listed, {})
    result["A/One.spoon2"]["archived"] = False
    for _ in range(2):
        result = await catalog.refresh(path, listed, result)
        assert _spoon(result, "A/One.spoon2", "One")["broken"] == "is archived"


async def test_a_spoon_that_never_worked_is_not_kept(github, tmp_path):
    listed = {"x/bundle": {"Alpha": {"category": "text"}}}
    _, after = await _refresh_twice(github, tmp_path, lambda _: None, listed)
    assert "broken" not in _spoon(after, name="Alpha")


async def test_an_unlisted_spoon_that_broke_is_not_kept(github, tmp_path):
    _, after = await _refresh_twice(github, tmp_path, lambda f: f.clear(), listed={})
    assert "x/bundle" not in after


async def test_a_directory_name_standing_in_for_the_spoon_name_is_cleaned(github, client):
    github["x/bundle"] = {"a\n\n@someone\n\n.spoon2/spoon.json": "{}"}
    [spoon] = (await catalog.build_catalog(client))["x/bundle"]["spoons"]
    assert spoon["name"] == "a @someone"


async def test_a_listed_spoon_whose_repo_github_blocked_is_flagged(github, monkeypatch, tmp_path):
    path = tmp_path / "catalog.json"
    before = await catalog.refresh(path, LISTED, {})
    error = GhError("blocked", status_code=451)
    monkeypatch.setattr(catalog, "gh_paths", _failing(catalog.gh_paths, "x/bundle", error))
    after = await catalog.refresh(path, LISTED, before)
    assert _spoon(after)["broken"] == "is no longer published"


async def test_a_repo_with_too_many_spoons_is_read_only_in_part(github, client, capsys):
    count = catalog.MAX_SPOONS_PER_REPO + 1
    github["x/bundle"] = {f"S{i}.spoon2/spoon.json": _manifest(f"S{i}") for i in range(count)}
    result = await catalog.build_catalog(client)
    assert len(result["x/bundle"]["spoons"]) == catalog.MAX_SPOONS_PER_REPO
    assert f"x/bundle has {count} spoons" in capsys.readouterr().err


def test_cli_rebuilds_a_missing_catalog(github, project):
    (project / "data/catalog.json").unlink()
    assert main(["--root", str(project), "discover"]) == 0
    assert (project / "data/catalog.json").exists()

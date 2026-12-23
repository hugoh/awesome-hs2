import json

import httpx2
import pytest

from awesome_hs2_tools import catalog
from awesome_hs2_tools.cli import main


def _repo(full_name, **overrides):
    return {
        "full_name": full_name,
        "html_url": f"https://github.com/{full_name}",
        "stargazers_count": 1,
        "pushed_at": "2026-12-01T00:00:00Z",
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

    monkeypatch.setattr(catalog, "gh_search_topic", search)
    monkeypatch.setattr(catalog, "gh_paths", paths)
    monkeypatch.setattr(catalog, "gh_file", file)
    return files


async def test_builds_one_sorted_catalog_from_both_topics(github, client):
    result = await catalog.build_catalog(client)

    assert list(result) == ["A/One.spoon2", "x/bundle"]
    assert result["A/One.spoon2"] == {
        "url": "https://github.com/A/One.spoon2",
        "stars": 1,
        "pushed_at": "2026-12-01T00:00:00Z",
        "archived": True,
        "spoons": [
            {
                "name": "One",
                "path": "",
                "author": "Jane",
                "version": "1.0.0",
                "description": "Foo.",
                "minimum_hs_version": None,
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
        raise httpx2.ConnectError("down")

    monkeypatch.setattr(catalog, "gh_paths", fail)
    path = tmp_path / "catalog.json"
    path.write_text("previous")
    with pytest.raises(httpx2.ConnectError):
        await catalog.refresh(path, [])
    assert path.read_text() == "previous"


async def test_includes_listed_repos_that_lost_their_topic(github, monkeypatch, client):
    async def repo(_client, name):
        return {"x/untagged": _repo("x/untagged")}.get(name)

    monkeypatch.setattr(catalog, "gh_repo", repo)
    github["x/untagged"] = {"spoon.json": _manifest("U"), "init.js": ""}
    result = await catalog.build_catalog(client, ["x/untagged", "x/deleted", "x/bundle"])
    assert list(result) == ["A/One.spoon2", "x/bundle", "x/untagged"]


def test_cli_writes_the_catalog(github, tmp_path, capsys):
    (tmp_path / "data").mkdir()
    (tmp_path / "data/spoons.yaml").write_text("x/bundle:\n  Zed: {category: text}\n")
    assert main(["--root", str(tmp_path), "catalog"]) == 0
    written = json.loads((tmp_path / "data/catalog.json").read_text())
    assert list(written) == ["A/One.spoon2", "x/bundle"]
    assert "3 spoons in 2 repos" in capsys.readouterr().out

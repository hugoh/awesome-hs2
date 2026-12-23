import json

import pytest
from asyncgh import GitHubClient


@pytest.fixture
async def client():
    """A real but unused GitHubClient, for functions that only pass it to a fake fetcher."""
    async with GitHubClient() as c:
        yield c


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
    repo = {"url": "https://github.com/x/a", "archived": False}
    catalog = {"x/a": repo | {"spoons": [spoon, spoon | {"name": "New"}]}}
    (data / "catalog.json").write_text(json.dumps(catalog))
    (data / "categories.yaml").write_text("- key: text\n  title: Text\n")
    (data / "spoons.yaml").write_text("x/a:\n  A: {category: text}\n")
    (data / "ignored.yaml").write_text("")
    return tmp_path

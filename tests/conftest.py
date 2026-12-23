import json

import httpx2
import pytest


@pytest.fixture
async def client():
    """An unused-but-real AsyncClient, for functions that only pass it through to a fake fetcher."""
    async with httpx2.AsyncClient() as c:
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
    repo = {"url": "https://github.com/x/a", "stars": 0, "pushed_at": "", "archived": False}
    catalog = {"x/a": repo | {"spoons": [spoon, spoon | {"name": "New"}]}}
    (data / "catalog.json").write_text(json.dumps(catalog))
    (data / "categories.yaml").write_text("- key: text\n  title: Text\n")
    (data / "spoons.yaml").write_text("x/a:\n  A: {category: text}\n")
    (data / "ignored.yaml").write_text("")
    return tmp_path

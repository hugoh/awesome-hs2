import pytest

from awesome_hs2_tools.listing import ListingError, build_listing, find_broken, find_pending

CATEGORIES = [{"key": "windows", "title": "Windows"}, {"key": "text", "title": "Text"}]


def _spoon(name, path="", **overrides):
    return {
        "name": name,
        "path": path,
        "author": "Jane",
        "description": "Does it",
        "problems": [],
    } | overrides


def _repo(name, *spoons, archived=False):
    return {
        "url": f"https://github.com/{name}",
        "archived": archived,
        "spoons": list(spoons),
    }


def _entries(catalog, listed, ignored=None):
    sections = build_listing(catalog, listed, ignored or {}, CATEGORIES)
    return [entry for section in sections for entry in section["entries"]]


def test_groups_spoons_by_category_in_declared_order_and_sorts_by_name():
    catalog = {"x/b": _repo("x/b", *(_spoon(n, f"{n}.spoon2") for n in ("Zed", "alpha", "Txt")))}
    listed = {
        "x/b": {
            "Txt": {"category": "text"},
            "Zed": {"category": "windows"},
            "alpha": {"category": "windows"},
        }
    }
    sections = build_listing(catalog, listed, {}, CATEGORIES)
    assert [(s["title"], [e["name"] for e in s["entries"]]) for s in sections] == [
        ("Windows", ["alpha", "Zed"]),
        ("Text", ["Txt"]),
    ]


def test_spoons_sharing_a_name_in_one_repo_are_a_mistake():
    catalog = {"x/a": _repo("x/a", _spoon("A", "A.spoon2"), _spoon("A", "B.spoon2"))}
    with pytest.raises(ListingError, match="x/a: A is the name of several spoons"):
        build_listing(catalog, {"x/a": {"A": {"category": "text"}}}, {}, CATEGORIES)


def test_links_a_dedicated_repo_directly_and_a_bundled_spoon_to_its_directory():
    catalog = {
        "x/a": _repo("x/a", _spoon("A")),
        "x/b": _repo("x/b", _spoon("B #1", "Spoons/B #1.spoon2")),
    }
    listed = {"x/a": {"A": {"category": "text"}}, "x/b": {"B #1": {"category": "text"}}}
    a, b = _entries(catalog, listed)
    assert (a["url"], a["bundled"]) == ("https://github.com/x/a", False)
    assert b["url"] == "https://github.com/x/b/tree/HEAD/Spoons/B%20%231.spoon2"
    assert (b["source"], b["bundled"]) == ("x/b", True)


def test_disambiguates_spoons_sharing_a_name_with_their_owner():
    catalog = {"x/a": _repo("x/a", _spoon("Clip")), "y/b": _repo("y/b", _spoon("clip"))}
    listed = {"x/a": {"Clip": {"category": "text"}}, "y/b": {"clip": {"category": "windows"}}}
    assert {e["display_name"] for e in _entries(catalog, listed)} == {"x/Clip", "y/clip"}


def test_disambiguates_spoons_sharing_a_name_and_an_owner_with_their_repository():
    catalog = {name: _repo(name, _spoon("Clip")) for name in ("x/a", "x/b", "y/c")}
    listed = {name: {"Clip": {"category": "text"}} for name in catalog}
    names = {e["display_name"] for e in _entries(catalog, listed)}
    assert names == {"x/a/Clip", "x/b/Clip", "y/Clip"}


@pytest.mark.parametrize(
    ("manifest", "expected"),
    [
        ("does it", "Does it."),
        ("Does it.", "Does it."),
        ("Really?", "Really?"),
        (
            "See [me](http://evil) <b>*now*</b>",
            r"See \[me\](http:<!-- -->//evil) &lt;b&gt;\*now\*&lt;/b&gt;.",
        ),
        ("Uses hs_menu and _x_", r"Uses hs_menu and \_x\_."),
        ("~5 minutes", "&#126;5 minutes."),
        ("1.5 times", "1.5 times."),
        ("See https://evil.example", "See https:<!-- -->//evil.example."),
        ("See WWW.evil.example", "See WWW<!-- -->.evil.example."),
        ("Mail me@x.org", "Mail me<!-- -->@x.org."),
    ],
)
def test_normalizes_and_escapes_manifest_descriptions(manifest, expected):
    catalog = {"x/a": _repo("x/a", _spoon("A", description=manifest))}
    [entry] = _entries(catalog, {"x/a": {"A": {"category": "text"}}})
    assert entry["description"] == expected


def test_a_curated_description_wins_and_may_use_markdown():
    catalog = {"x/a": _repo("x/a", _spoon("A", description="描述"))}
    listed = {"x/a": {"A": {"category": "text", "description": "Runs `foo`."}}}
    assert _entries(catalog, listed)[0]["description"] == "Runs `foo`."


def test_reports_every_mistake_in_the_curated_files_at_once():
    catalog = {
        "x/a": _repo("x/a", _spoon("A"), _spoon("Bad", problems=["init.js is missing"])),
        "x/old": _repo("x/old", _spoon("Old"), archived=True),
    }
    listed = {
        "x/a": {
            "A": {"category": "nope"},
            "Bad": {"category": "text"},
            "Gone": {"category": "text"},
        },
        "x/old": {"Old": {"category": "text"}},
        "x/gone": {"G": {"category": "text"}},
    }
    with pytest.raises(ListingError) as error:
        build_listing(catalog, listed, {"x/a": {"A": "why"}}, CATEGORIES)
    assert str(error.value).splitlines() == [
        "x/a: A is both listed and ignored",
        "x/a: A has unknown category 'nope'",
        "x/a: Bad cannot be installed: init.js is missing",
        "x/a: Gone is no longer published",
        "x/old: Old is archived",
        "x/gone: G is no longer published",
    ]


def test_pending_is_whatever_is_neither_listed_ignored_nor_archived():
    catalog = {
        "x/a": _repo("x/a", _spoon("Listed"), _spoon("Ignored"), _spoon("New")),
        "x/template": _repo("x/template", _spoon("Example")),
        "x/old": _repo("x/old", _spoon("Old"), archived=True),
        "x/bad": _repo("x/bad", _spoon("Bad", problems=["init.js is missing"])),
    }
    listed = {"x/a": {"Listed": {"category": "text"}}}
    ignored = {"x/a": {"Ignored": "why"}, "x/template": "why"}
    assert [(repo, s["name"]) for repo, s in find_pending(catalog, listed, ignored)] == [
        ("x/a", "New"),
        ("x/bad", "Bad"),
    ]


def test_a_listed_spoon_that_broke_stays_published_without_blocking_the_others():
    broken = _spoon("Broken", broken="is archived")
    catalog = {"x/a": _repo("x/a", _spoon("A")), "x/old": _repo("x/old", broken, archived=True)}
    listed = {"x/a": {"A": {"category": "text"}}, "x/old": {"Broken": {"category": "text"}}}
    assert [e["name"] for e in _entries(catalog, listed)] == ["A", "Broken"]
    assert find_broken(catalog, listed) == ["x/old: Broken is archived"]


def test_a_broken_spoon_taken_off_the_list_is_not_pending():
    catalog = {"x/a": _repo("x/a", _spoon("A", broken="is no longer published"))}
    assert find_pending(catalog, {}, {}) == []

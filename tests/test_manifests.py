import json

import pytest

from awesome_hs2_tools.manifests import MAX_TEXT, SpoonLocation, find_spoons, parse_manifest

VALID = {"name": "Foo", "author": "Jane", "version": "1.0.0", "description": "Does foo."}
PARSED = {"name": "Foo", "author": "Jane", "description": "Does foo."}


def test_finds_a_repo_dedicated_to_one_spoon():
    paths = ["README.md", "init.js", "spoon.json", "lib/ps.js"]
    assert find_spoons(paths) == [SpoonLocation(path="", problems=())]


def test_finds_bundled_spoons_at_the_top_level_and_in_the_spoons_directory():
    paths = [
        "B.spoon2/init.js",
        "B.spoon2/spoon.json",
        "Spoons/A.spoon2/init.js",
        "Spoons/A.spoon2/spoon.json",
    ]
    assert find_spoons(paths) == [
        SpoonLocation(path="B.spoon2", problems=()),
        SpoonLocation(path="Spoons/A.spoon2", problems=()),
    ]


@pytest.mark.parametrize(
    "path",
    [
        "tools/tests/fixtures/Example.spoon2/spoon.json",
        "home/.config/Hammerspoon2/Spoons/A.spoon2/spoon.json",
        "schema/spoon.schema.json",
    ],
)
def test_ignores_manifests_the_installer_would_not_look_at(path):
    assert find_spoons([path, path.replace("spoon.json", "init.js")]) == []


def test_flags_a_spoon_directory_without_the_spoon2_suffix():
    [spoon] = find_spoons(["Spoons/PaperWM/spoon.json", "Spoons/PaperWM/init.js"])
    assert spoon.problems == ("directory name does not end in .spoon2",)


def test_flags_a_spoon_without_init_js():
    [spoon] = find_spoons(["A.spoon2/spoon.json"])
    assert spoon.problems == ("init.js is missing",)


def test_keeps_only_the_published_fields_of_a_valid_manifest():
    manifest, problems = parse_manifest(json.dumps(VALID | {"minimumHSVersion": "1.0.0-beta.5"}))
    assert manifest == PARSED
    assert problems == ()


def test_collapses_whitespace_in_text_fields():
    manifest, _ = parse_manifest(json.dumps(VALID | {"description": " Does\n  foo. "}))
    assert manifest["description"] == "Does foo."


def test_removes_control_characters():
    manifest, _ = parse_manifest(json.dumps(VALID | {"description": "Does\x1b[31m \x9bfoo.\x00"}))
    assert manifest["description"] == "Does [31m foo."


@pytest.mark.parametrize(
    ("author", "expected"),
    [
        ("Jane Dev <jane@example.com>", "Jane Dev"),
        ("Jane (jane@example.com)", "Jane"),
        ("jane@example.com", ""),
        ("Jane", "Jane"),
    ],
)
def test_never_republishes_author_email_addresses(author, expected):
    manifest, problems = parse_manifest(json.dumps(VALID | {"author": author}))
    assert manifest["author"] == expected
    assert problems == ()


@pytest.mark.parametrize("field", ["name", "author", "version", "description"])
@pytest.mark.parametrize("value", [None, "", "  ", 3])
def test_flags_required_fields_hammerspoon_would_reject(field, value):
    _, problems = parse_manifest(json.dumps(VALID | {field: value}))
    assert problems == (f"spoon.json has no valid {field}",)


@pytest.mark.parametrize("text", ["{not json", "[]", '"x"', "[" * 200_000, "9" * 5_000])
def test_flags_a_manifest_that_is_not_a_json_object(text):
    manifest, problems = parse_manifest(text)
    assert manifest["name"] == ""
    assert problems == ("spoon.json is not a JSON object",)


def test_replaces_text_that_cannot_be_encoded():
    manifest, _ = parse_manifest(json.dumps(VALID | {"description": "Does \ud800 foo."}))
    assert manifest["description"] == "Does ? foo."


@pytest.mark.parametrize("field", ["name", "author", "description"])
def test_shortens_overlong_text(field):
    manifest, problems = parse_manifest(json.dumps(VALID | {field: "a" * 1_000_000}))
    assert manifest[field] == "a" * (MAX_TEXT - 1) + "…"
    assert problems == ()

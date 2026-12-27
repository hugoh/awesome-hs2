"""Find Spoons in a repository's file list, and read their spoon.json manifests.

Mirrors how Hammerspoon 2 installs from a `source`: a repository is either one
Spoon, or holds `*.spoon2` directories at its top level or in `Spoons/`.
https://www.hammerspoon.org/2/main/js/spoons-guide.html
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

MANIFEST_RE = re.compile(r"^(?P<dir>(?:(?:Spoons/)?[^/]+/)?)spoon\.json$")
EMAIL_RE = re.compile(r"\s*[<(]?[^\s<>()]+@[^\s<>()]+[>)]?")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
REQUIRED_FIELDS = ("name", "author", "version", "description")
# Longer than any real field, and short enough to keep reports and regexes in check.
MAX_TEXT = 500


@dataclass(frozen=True)
class SpoonLocation:
    path: str
    problems: tuple[str, ...]


def find_spoons(paths: Iterable[str]) -> list[SpoonLocation]:
    files = set(paths)
    spoons = []
    for file in sorted(files):
        match = MANIFEST_RE.match(file)
        if not match:
            continue
        directory = match["dir"]
        problems = []
        if directory and not directory.endswith(".spoon2/"):
            problems.append("directory name does not end in .spoon2")
        if f"{directory}init.js" not in files:
            problems.append("init.js is missing")
        spoons.append(SpoonLocation(path=directory.rstrip("/"), problems=tuple(problems)))
    return spoons


def clean_text(value: Any) -> str:
    """Third-party text on a single line, short, and safe to print and encode."""
    if not isinstance(value, str):
        return ""
    # JSON can escape half of a surrogate pair, which can't be written as UTF-8.
    text = " ".join(CONTROL_RE.sub(" ", value).encode(errors="replace").decode().split())
    return text if len(text) <= MAX_TEXT else f"{text[: MAX_TEXT - 1]}…"


def parse_manifest(text: str) -> tuple[dict[str, str], tuple[str, ...]]:
    """Return (manifest fields, reasons Hammerspoon 2 would refuse to load it)."""
    try:
        raw = json.loads(text)
    except (ValueError, RecursionError):  # invalid, or a number or nesting beyond Python's limits
        raw = None
    is_object = isinstance(raw, dict)
    data = raw if is_object else {}

    manifest = {field: clean_text(data.get(field)) for field in REQUIRED_FIELDS}
    if is_object:
        problems = tuple(f"spoon.json has no valid {f}" for f in REQUIRED_FIELDS if not manifest[f])
    else:
        problems = ("spoon.json is not a JSON object",)

    del manifest["version"]  # required, but not shown: storing it would only add noise to diffs
    manifest["author"] = EMAIL_RE.sub("", manifest["author"]).strip()
    return manifest, problems

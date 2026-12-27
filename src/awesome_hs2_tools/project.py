"""Where the list's files live, and how to load them."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

DEFAULT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Project:
    root: Path = DEFAULT_ROOT

    @property
    def readme_path(self) -> Path:
        return self.root / "README.md"

    @property
    def catalog_path(self) -> Path:
        return self.root / "data" / "catalog.json"

    def _yaml(self, name: str) -> Any:
        return yaml.safe_load((self.root / "data" / name).read_text(encoding="utf-8"))

    def catalog(self) -> dict[str, Any]:
        path = self.catalog_path
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def listed(self) -> dict[str, Any]:
        """An entry left empty is an empty mapping, for `find_mistakes` to report."""
        repos = self._yaml("spoons.yaml") or {}
        return {
            repo: {name: curated or {} for name, curated in (spoons or {}).items()}
            for repo, spoons in repos.items()
        }

    def ignored(self) -> dict[str, Any]:
        return self._yaml("ignored.yaml") or {}

    def categories(self) -> list[dict[str, str]]:
        return self._yaml("categories.yaml")

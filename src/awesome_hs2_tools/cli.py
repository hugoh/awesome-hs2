from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from awesome_hs2_tools.catalog import DEFAULT_CATALOG_PATH, refresh


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="awesome-hs2")
    subparsers = parser.add_subparsers(dest="command", required=True)
    catalog_parser = subparsers.add_parser("catalog", help="Refresh the catalog from GitHub")
    catalog_parser.add_argument("output", nargs="?", type=Path, default=DEFAULT_CATALOG_PATH)
    args = parser.parse_args(argv)

    catalog = asyncio.run(refresh(args.output))
    count = sum(len(repo["spoons"]) for repo in catalog.values())
    print(f"{count} spoons in {len(catalog)} repos")
    return 0

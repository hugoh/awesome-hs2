"""Bounded async fan-out with a progress bar on stderr, keeping stdout for reports."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterable

from rich.console import Console
from rich.progress import Progress

from awesome_hs2_tools.http import MAX_CONCURRENCY

_console = Console(stderr=True)


async def parallel_map[T, R](
    fn: Callable[[T], Awaitable[R]],
    items: Iterable[T],
    description: str,
    max_concurrency: int = MAX_CONCURRENCY,
) -> list[R]:
    """Await fn(item) for every item concurrently, preserving input order in the result."""
    items = list(items)
    if not items:
        return []

    semaphore = asyncio.Semaphore(max_concurrency)

    with Progress(console=_console, transient=True) as progress:
        task_id = progress.add_task(description, total=len(items))

        async def run_one(item: T) -> R:
            async with semaphore:
                result = await fn(item)
            progress.advance(task_id)
            return result

        return await asyncio.gather(*(run_one(item) for item in items))

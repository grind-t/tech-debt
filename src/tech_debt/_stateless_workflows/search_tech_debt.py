import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence
from pathlib import PurePath
from typing import Protocol, overload

from pydantic import TypeAdapter

from tech_debt._entities.defect import Defect
from tech_debt._entities.formatted_findings import FormattedFindings
from tech_debt._entities.minimal_findings import MinimalFindings
from tech_debt._entities.search_tech_debt_prompt import (
    FORMAT_FINDINGS_PROMPT,
    SEARCH_TECH_DEBT_PROMPT,
)
from tech_debt._stateless_computations.distribute_files import distribute_files


class AgentSession(Protocol):
    @overload
    async def next_turn[Response](
        self, prompt: str, schema: TypeAdapter[Response], /
    ) -> Response: ...

    @overload
    async def next_turn(self, prompt: str, schema: None = None, /) -> str: ...


async def search_tech_debt(
    create_session: Callable[[], Awaitable[AgentSession]],
    files: Mapping[PurePath, int],
    parallelism: int,
    *,
    log_info: Callable[[str], None],
) -> list[Defect]:
    distribution = distribute_files(files, parallelism)
    if len(distribution) < parallelism:
        log_info(f"Reduced parallelism from {parallelism} to {len(distribution)}.")

    async with asyncio.TaskGroup() as group:
        searches = [
            group.create_task(_search_tech_debt_session(create_session, scope))
            for scope in distribution
        ]
    return [defect for search in searches for defect in search.result()]


async def _search_tech_debt_session(
    create_session: Callable[[], Awaitable[AgentSession]], paths: Sequence[PurePath]
) -> list[Defect]:
    session = await create_session()
    await session.next_turn(
        SEARCH_TECH_DEBT_PROMPT.format(paths=", ".join(map(str, paths))),
        TypeAdapter(MinimalFindings),
    )
    findings = await session.next_turn(
        FORMAT_FINDINGS_PROMPT, TypeAdapter(FormattedFindings)
    )
    return findings.result

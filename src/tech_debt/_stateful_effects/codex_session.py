from typing import Self, overload

from openai_codex import AsyncCodex, AsyncThread, Sandbox
from openai_codex.types import TurnStatus
from pydantic import TypeAdapter

from tech_debt._entities.agent_config import AgentConfig
from tech_debt._stateless_workflows.search_tech_debt import AgentSession


class CodexSession(AgentSession):
    def __init__(self, thread: AsyncThread) -> None:
        self._thread = thread

    @classmethod
    async def create(cls, codex: AsyncCodex, config: AgentConfig) -> Self:
        thread = await codex.thread_start(
            sandbox=Sandbox.read_only,
            ephemeral=True,
            model=config.model,
            config=(
                {"model_reasoning_effort": config.reasoning_effort}
                if config.reasoning_effort is not None
                else None
            ),
        )
        return cls(thread)

    @overload
    async def next_turn[Response](
        self, prompt: str, schema: TypeAdapter[Response]
    ) -> Response: ...

    @overload
    async def next_turn(self, prompt: str, schema: None = None) -> str: ...

    async def next_turn[Response](
        self, prompt: str, schema: TypeAdapter[Response] | None = None
    ) -> Response | str:
        output_schema = schema.json_schema() if schema is not None else None
        turn = await self._thread.run(prompt, output_schema=output_schema)

        if turn.status != TurnStatus.completed:
            detail = turn.error.message if turn.error else turn.status.value
            raise RuntimeError(f"Codex turn failed: {detail}")
        if turn.final_response is None:
            raise RuntimeError("Codex did not return a final response")

        if schema is None:
            return turn.final_response
        return schema.validate_json(turn.final_response)

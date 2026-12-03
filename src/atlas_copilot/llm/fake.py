"""Scripted provider for deterministic, offline tests."""

import asyncio
from time import perf_counter

from pydantic import BaseModel

from atlas_copilot.llm.client import LLMReply


class FakeLLM:
    """Return scripted replies in order and expose received prompts to tests."""

    model = "fake"

    def __init__(
        self,
        *responses: str | Exception,
        delay: float = 0.0,
    ) -> None:
        self._responses = list(responses)
        self.delay = delay
        self.calls = 0
        self.seen_messages: list[list[dict[str, str]]] = []

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int = 400,
        temperature: float = 0.0,
        schema: type[BaseModel] | None = None,
    ) -> LLMReply:
        del max_tokens, temperature, schema
        self.calls += 1
        self.seen_messages.append([message.copy() for message in messages])
        started = perf_counter()
        if self.delay:
            await asyncio.sleep(self.delay)
        if not self._responses:
            raise RuntimeError("fake provider has no scripted response remaining")
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return LLMReply(
            text=response,
            model=self.model,
            input_tokens=max(1, len(str(messages).encode("utf-8")) // 4),
            output_tokens=max(1, len(response.encode("utf-8")) // 4),
            finish_reason="stop",
            latency_ms=int((perf_counter() - started) * 1000),
        )

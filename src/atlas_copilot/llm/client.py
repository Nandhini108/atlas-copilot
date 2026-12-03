"""Shared language-model provider contract."""

from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel


@dataclass(frozen=True, slots=True)
class LLMReply:
    """Provider-neutral response and usage metadata."""

    text: str
    model: str
    input_tokens: int
    output_tokens: int
    finish_reason: str | None
    latency_ms: int
    refusal: str | None = None


class LLMClient(Protocol):
    """Interface implemented by production and test model providers."""

    model: str

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        schema: type[BaseModel] | None = None,
        max_tokens: int = 400,
        temperature: float = 0.0,
    ) -> LLMReply: ...

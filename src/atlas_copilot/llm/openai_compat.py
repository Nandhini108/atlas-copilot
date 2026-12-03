"""Adapter for OpenAI and OpenAI-compatible chat-completions APIs."""

from time import perf_counter
from typing import cast

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageParam
from openai.types.shared_params.response_format_json_schema import (
    ResponseFormatJSONSchema,
)
from pydantic import BaseModel

from atlas_copilot.llm.client import LLMReply


def _response_format(
    schema: type[BaseModel] | None,
) -> ResponseFormatJSONSchema | None:
    if schema is None:
        return None
    return {
        "type": "json_schema",
        "json_schema": {
            "name": schema.__name__.lower(),
            "strict": True,
            "schema": schema.model_json_schema(),
        },
    }


class OpenAICompatible:
    """Translate the shared provider contract to the OpenAI SDK."""

    def __init__(self, client: AsyncOpenAI, model: str) -> None:
        self.client = client
        self.model = model

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        schema: type[BaseModel] | None = None,
        max_tokens: int = 400,
        temperature: float = 0.0,
    ) -> LLMReply:
        started = perf_counter()
        response_format = _response_format(schema)
        request_messages = cast("list[ChatCompletionMessageParam]", messages)
        if response_format is None:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=request_messages,
                max_tokens=max_tokens,
                temperature=temperature,
            )
        else:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=request_messages,
                max_tokens=max_tokens,
                temperature=temperature,
                response_format=response_format,
            )
        if not response.choices:
            raise RuntimeError("model returned no choices")
        if response.usage is None:
            raise RuntimeError("model response omitted token usage")

        choice = response.choices[0]
        content = choice.message.content
        return LLMReply(
            text=content or "",
            model=response.model,
            input_tokens=response.usage.prompt_tokens,
            output_tokens=response.usage.completion_tokens,
            finish_reason=choice.finish_reason,
            latency_ms=int((perf_counter() - started) * 1000),
            refusal=choice.message.refusal,
        )

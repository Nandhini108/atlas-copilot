"""Structured ticket summarization, retries, and process-wide cost budgeting."""

import asyncio
import json
from dataclasses import dataclass, field
from time import perf_counter

from pydantic import ValidationError

from atlas_copilot.api.schemas import TicketSummary
from atlas_copilot.llm.client import LLMClient, LLMReply

SYSTEM_PROMPT = (
    "Summarize IT support tickets for triage. Use only facts in the ticket. "
    "Classify severity as critical when many users or revenue are blocked now, "
    "high when a team is blocked or a deadline is at risk, medium when service "
    "is degraded but workable, and low for requests or questions. Use access "
    "for permissions, network for connectivity, billing for charges, bug for "
    "product malfunctions, and other when none fit. Return only the requested "
    "structured data."
)


class BudgetExceeded(RuntimeError):
    """Raised when the next call would exceed a request or process budget."""

    def __init__(self, message: str, replies: list[LLMReply]) -> None:
        super().__init__(message)
        self.replies = replies


class InvalidModelOutput(RuntimeError):
    """Raised when bounded schema correction attempts are exhausted."""

    def __init__(self, replies: list[LLMReply]) -> None:
        super().__init__("model output did not match the required schema")
        self.replies = replies


class ModelResponseError(RuntimeError):
    """Raised for a refusal or a truncated structured response."""

    def __init__(self, message: str, replies: list[LLMReply]) -> None:
        super().__init__(message)
        self.replies = replies


class ModelProviderError(RuntimeError):
    """Raised when a provider call fails without a usable model response."""

    def __init__(self, replies: list[LLMReply]) -> None:
        super().__init__("model provider request failed")
        self.replies = replies


@dataclass(slots=True)
class CallUsage:
    """Aggregated usage for all provider attempts in one API request."""

    attempts: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0


@dataclass(slots=True, frozen=True)
class _Reservation:
    worst_case_usd: float


class Budget:
    """Reserve worst-case cost before calls and settle against reported usage."""

    def __init__(
        self,
        *,
        cap_usd: float,
        max_call_usd: float,
        input_price_per_million_usd: float,
        output_price_per_million_usd: float,
    ) -> None:
        self.cap_usd = cap_usd
        self.max_call_usd = max_call_usd
        self.input_price_per_million_usd = input_price_per_million_usd
        self.output_price_per_million_usd = output_price_per_million_usd
        self.spent_usd = 0.0
        self._reserved_usd = 0.0
        self._lock = asyncio.Lock()

    async def reserve(
        self,
        *,
        input_bytes: int,
        max_output_tokens: int,
        replies: list[LLMReply],
    ) -> _Reservation:
        estimated_input_tokens = input_bytes + 1000
        worst_case = (
            estimated_input_tokens * self.input_price_per_million_usd
            + max_output_tokens * self.output_price_per_million_usd
        ) / 1_000_000
        if worst_case > self.max_call_usd:
            raise BudgetExceeded("request exceeds the per-call cost limit", replies)

        async with self._lock:
            if self.spent_usd + self._reserved_usd + worst_case > self.cap_usd:
                raise BudgetExceeded("process cost budget is exhausted", replies)
            self._reserved_usd += worst_case
        return _Reservation(worst_case_usd=worst_case)

    async def settle(
        self,
        reservation: _Reservation,
        *,
        actual_cost_usd: float,
    ) -> None:
        async with self._lock:
            self._reserved_usd -= reservation.worst_case_usd
            self.spent_usd += actual_cost_usd

    async def settle_unknown(self, reservation: _Reservation) -> None:
        """Charge the reserved maximum if a provider call's actual usage is unknown."""
        await self.settle(
            reservation,
            actual_cost_usd=reservation.worst_case_usd,
        )

    def cost(self, *, input_tokens: int, output_tokens: int) -> float:
        return (
            input_tokens * self.input_price_per_million_usd
            + output_tokens * self.output_price_per_million_usd
        ) / 1_000_000


@dataclass(slots=True)
class SummaryService:
    """Create validated summaries with bounded retries and cost controls."""

    llm: LLMClient
    budget: Budget
    max_attempts: int
    max_output_tokens: int
    usage: CallUsage = field(default_factory=CallUsage)

    async def summarize(self, text: str) -> TicketSummary:
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ]
        replies: list[LLMReply] = []
        schema_bytes = json.dumps(TicketSummary.model_json_schema()).encode("utf-8")

        for attempt in range(self.max_attempts):
            prompt_bytes = json.dumps(messages, ensure_ascii=False).encode("utf-8")
            reservation = await self.budget.reserve(
                input_bytes=len(prompt_bytes) + len(schema_bytes),
                max_output_tokens=self.max_output_tokens,
                replies=replies,
            )
            started = perf_counter()
            self.usage.attempts += 1
            try:
                reply = await self.llm.complete(
                    messages,
                    schema=TicketSummary,
                    max_tokens=self.max_output_tokens,
                    temperature=0.0,
                )
            except asyncio.CancelledError:
                await self.budget.settle_unknown(reservation)
                self.usage.cost_usd += reservation.worst_case_usd
                self.usage.latency_ms += int((perf_counter() - started) * 1000)
                raise
            except Exception:
                await self.budget.settle_unknown(reservation)
                self.usage.cost_usd += reservation.worst_case_usd
                self.usage.latency_ms += int((perf_counter() - started) * 1000)
                raise ModelProviderError(replies) from None

            replies.append(reply)
            cost = self.budget.cost(
                input_tokens=reply.input_tokens,
                output_tokens=reply.output_tokens,
            )
            await self.budget.settle(reservation, actual_cost_usd=cost)
            self.usage.input_tokens += reply.input_tokens
            self.usage.output_tokens += reply.output_tokens
            self.usage.cost_usd += cost
            self.usage.latency_ms += reply.latency_ms

            if reply.refusal:
                raise ModelResponseError("model refused the request", replies)
            if reply.finish_reason == "length":
                raise ModelResponseError("model response was truncated", replies)
            if not reply.text.strip():
                raise ModelResponseError("model returned an empty response", replies)
            try:
                return TicketSummary.model_validate_json(reply.text)
            except ValidationError:
                if attempt == self.max_attempts - 1:
                    raise InvalidModelOutput(replies) from None
                messages = [
                    *messages,
                    {"role": "assistant", "content": reply.text},
                    {
                        "role": "user",
                        "content": (
                            "Your previous response did not match the required "
                            "schema. Correct it and return only valid JSON."
                        ),
                    },
                ]

        raise InvalidModelOutput(replies)

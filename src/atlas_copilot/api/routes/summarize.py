"""Ticket summarization endpoint."""

import asyncio
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, HTTPException, status

from atlas_copilot.api.deps import (
    BudgetDep,
    LLMDep,
    SettingsDep,
    StoreDep,
    TelemetryWriterDep,
)
from atlas_copilot.api.schemas import SummarizeIn, SummarizeOut, SummaryTelemetry
from atlas_copilot.llm.service import (
    BudgetExceeded,
    CallUsage,
    InvalidModelOutput,
    ModelProviderError,
    ModelResponseError,
    SummaryService,
)

router = APIRouter(tags=["summarization"])


@router.post(
    "/summarize",
    response_model=SummarizeOut,
    responses={
        404: {"description": "Document not found"},
        422: {"description": "Invalid request or unsupported document"},
        429: {"description": "Model cost budget exceeded"},
        502: {"description": "Model output could not be validated"},
        503: {"description": "Model provider is not configured or unavailable"},
        504: {"description": "Model request timed out"},
    },
    summary="Summarize a support ticket",
)
async def summarize(
    body: SummarizeIn,
    store: StoreDep,
    settings: SettingsDep,
    llm: LLMDep,
    budget: BudgetDep,
    telemetry_writer: TelemetryWriterDep,
) -> SummarizeOut:
    """Return validated ticket fields and persist per-request cost telemetry."""
    if body.document_id is not None:
        document = store.get(body.document_id)
        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="document not found",
            )
        if document.kind != "ticket":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="only ticket documents can be summarized",
            )
        text = document.text
    else:
        if body.text is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="ticket text is required",
            )
        text = body.text
    if len(text) > 8000:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="ticket text exceeds the 8000-character limit",
        )

    usage = CallUsage()
    telemetry = SummaryTelemetry(
        request_id=uuid4(),
        timestamp=datetime.now(UTC),
        model=llm.model,
        input_tokens=0,
        output_tokens=0,
        cost_usd=0,
        latency_ms=0,
        attempts=0,
        outcome="provider_error",
    )
    service = SummaryService(
        llm=llm,
        budget=budget,
        max_attempts=settings.llm_max_attempts,
        max_output_tokens=settings.llm_max_output_tokens,
        usage=usage,
    )

    try:
        async with asyncio.timeout(settings.llm_timeout_seconds):
            summary = await service.summarize(text)
        telemetry.outcome = "ok"
        _apply_usage(telemetry, usage)
        return SummarizeOut(summary=summary, telemetry=telemetry)
    except BudgetExceeded as error:
        telemetry.outcome = "budget_exceeded"
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
        ) from error
    except InvalidModelOutput as error:
        telemetry.outcome = "invalid_output"
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="model output failed schema validation",
        ) from error
    except ModelResponseError as error:
        telemetry.outcome = "invalid_output"
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(error),
        ) from error
    except TimeoutError as error:
        telemetry.outcome = "timeout"
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="model request timed out",
        ) from error
    except ModelProviderError as error:
        telemetry.outcome = "provider_error"
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="model provider request failed",
        ) from error
    finally:
        _apply_usage(telemetry, usage)
        await telemetry_writer.write(telemetry)


def _apply_usage(telemetry: SummaryTelemetry, usage: CallUsage) -> None:
    telemetry.input_tokens = usage.input_tokens
    telemetry.output_tokens = usage.output_tokens
    telemetry.cost_usd = usage.cost_usd
    telemetry.latency_ms = usage.latency_ms
    telemetry.attempts = usage.attempts

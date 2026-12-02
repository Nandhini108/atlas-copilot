from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

from atlas_copilot.errors import InvalidAgentRun

type AgentRunStatus = Literal["pending", "running", "succeeded", "failed"]


def now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class AgentRun:
    run_id: str
    agent_name: str
    status: AgentRunStatus = "pending"
    started_at: datetime = field(default_factory=now)
    finished_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.run_id.strip():
            raise InvalidAgentRun("run_id must not be blank")
        if not self.agent_name.strip():
            raise InvalidAgentRun("agent_name must not be blank")
        if self.status not in {"pending", "running", "succeeded", "failed"}:
            raise InvalidAgentRun(f"invalid status: {self.status!r}")
        if self.started_at.tzinfo is None or self.started_at.utcoffset() is None:
            raise InvalidAgentRun("started_at must be timezone-aware")
        if self.finished_at is not None:
            if self.finished_at.tzinfo is None or self.finished_at.utcoffset() is None:
                raise InvalidAgentRun("finished_at must be timezone-aware")
            if self.finished_at < self.started_at:
                raise InvalidAgentRun("finished_at cannot precede started_at")

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Literal

from atlas_copilot.errors import InvalidTicket

type Priority = Literal["low", "medium", "high"]
type Status = Literal["open", "closed"]


def now() -> datetime:
    return datetime.now(UTC)


def parse_priority(value: str) -> Priority:
    match value:
        case "low" | "medium" | "high":
            return value
        case _:
            raise InvalidTicket(f"bad priority: {value!r}")


@dataclass(frozen=True, slots=True)
class Ticket:
    id: int
    title: str
    priority: Priority = "medium"
    status: Status = "open"
    tags: tuple[str, ...] = ()
    created_at: datetime = field(default_factory=now)

    def __post_init__(self) -> None:
        if self.id <= 0:
            raise InvalidTicket(f"id must be positive: {self.id}")
        if not self.title.strip():
            raise InvalidTicket("title must not be blank")
        parse_priority(self.priority)

    @classmethod
    def from_row(cls, row: dict[str, str]) -> "Ticket":
        try:
            ticket_id = int(row["id"])
            title = row["title"].strip()
        except (KeyError, ValueError) as error:
            raise InvalidTicket(f"bad row: {row!r}") from error
        return cls(ticket_id, title, parse_priority(row.get("priority", "medium")))

    def close(self) -> "Ticket":
        return replace(self, status="closed")

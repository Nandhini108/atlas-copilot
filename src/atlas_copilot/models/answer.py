from dataclasses import dataclass
from math import isfinite

from atlas_copilot.errors import InvalidAnswer


@dataclass(frozen=True, slots=True)
class Answer:
    question: str
    text: str
    citations: tuple[str, ...] = ()
    confidence: float = 0.0

    def __post_init__(self) -> None:
        if not self.question.strip():
            raise InvalidAnswer("question must not be blank")
        if not self.text.strip():
            raise InvalidAnswer("answer text must not be blank")
        if any(not citation.strip() for citation in self.citations):
            raise InvalidAnswer("citations must not be blank")
        if not isfinite(self.confidence) or not 0.0 <= self.confidence <= 1.0:
            raise InvalidAnswer(f"confidence out of range: {self.confidence}")

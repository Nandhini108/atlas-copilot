from dataclasses import dataclass

from atlas_copilot.errors import InvalidDocument


@dataclass(frozen=True, slots=True)
class Document:
    id: str
    title: str
    text: str
    source: str

    def __post_init__(self) -> None:
        if not self.text.strip():
            raise InvalidDocument(f"document {self.id} has no text")

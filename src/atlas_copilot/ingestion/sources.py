"""Markdown, CSV, and REST source adapters."""

from __future__ import annotations

import csv
import logging
import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any, Protocol

import httpx
import yaml

from atlas_copilot.ingestion.http import FetchResult, fetch_pages
from atlas_copilot.ingestion.schema import CorpusSource, SourceIssue

logger = logging.getLogger(__name__)
_FRONT_MATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.DOTALL)
_SECTION = re.compile(r"^## +(.+?)\s*$", re.MULTILINE)

type RawRecord = dict[str, Any] | SourceIssue


class Source(Protocol):
    """A loader that yields normalized source envelopes, not domain objects."""

    name: CorpusSource

    def load(self) -> Iterable[RawRecord]: ...


def _metadata_strings(values: MappingLike) -> dict[str, str]:
    result: dict[str, str] = {}
    for key, value in values.items():
        if value is None:
            continue
        if isinstance(value, (list, tuple)):
            result[str(key)] = "; ".join(str(item) for item in value)
        else:
            result[str(key)] = str(value)
    return result


class MappingLike(Protocol):
    def items(self) -> Iterable[tuple[object, object]]: ...


def _markdown_records(text: str, doc_id: str) -> list[dict[str, object]]:
    metadata: dict[str, object] = {}
    match = _FRONT_MATTER.match(text)
    if match is not None:
        loaded = yaml.safe_load(match.group(1))
        if loaded is None:
            loaded = {}
        if not isinstance(loaded, dict):
            raise ValueError("front matter must be a mapping")
        metadata = loaded
        text = text[match.end() :]

    sections = list(_SECTION.finditer(text))
    owner = metadata.get("owner", "")
    tags = metadata.get("tags", "")
    updated = metadata.get("updated")
    created_at = updated.isoformat() if hasattr(updated, "isoformat") else updated
    shared = {
        "doc": doc_id,
        "owner": str(owner),
        "tags": _metadata_strings({"tags": tags}).get("tags", ""),
    }

    if not sections:
        heading = re.search(r"^# +(.+?)\s*$", text, re.MULTILINE)
        title = (
            heading.group(1).strip() if heading else doc_id.replace("-", " ").title()
        )
        return [
            {
                "id": f"kb:{doc_id}#1",
                "title": title,
                "text": text.strip(),
                "metadata": shared,
                "created_at": created_at,
            }
        ]

    records: list[dict[str, object]] = []
    for index, section in enumerate(sections, start=1):
        end = sections[index].start() if index < len(sections) else len(text)
        section_text = text[section.end() : end].strip()
        records.append(
            {
                "id": f"kb:{doc_id}#{index}",
                "title": section.group(1).strip(),
                "text": section_text,
                "metadata": shared | {"heading": section.group(1).strip()},
                "created_at": created_at,
            }
        )
    return records


class MarkdownSource:
    name: CorpusSource = "markdown"

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def load(self) -> Iterator[RawRecord]:
        for path in sorted(self.folder.rglob("*.md")):
            try:
                text = path.read_text(encoding="utf-8")
                doc_id = path.relative_to(self.folder).with_suffix("").as_posix()
                yield from _markdown_records(text, doc_id)
            except (OSError, UnicodeDecodeError, yaml.YAMLError, ValueError) as error:
                logger.warning("Skipping malformed Markdown file %s: %s", path, error)
                yield SourceIssue(
                    source=self.name,
                    record_id=path.stem,
                    message=f"could not parse Markdown file ({type(error).__name__})",
                )


class CsvSource:
    name: CorpusSource = "csv"
    REQUIRED_COLUMNS = frozenset({"id", "title"})

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> Iterator[RawRecord]:
        with self.path.open(newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            columns = set(reader.fieldnames or ())
            missing = self.REQUIRED_COLUMNS - columns
            if missing:
                raise ValueError(f"CSV is missing required columns: {sorted(missing)}")
            for line_number, row in enumerate(reader, start=2):
                if None in row:
                    logger.warning("CSV row %d has extra columns", line_number)
                    row.pop(None, None)
                raw: dict[str, Any] = dict(row)
                yield raw


class ApiSource:
    name: CorpusSource = "api"

    def __init__(
        self,
        client: httpx.Client,
        *,
        path: str = "/tickets",
        page_size: int = 20,
        tries: int = 5,
    ) -> None:
        self.client = client
        self.path = path
        self.page_size = page_size
        self.tries = tries
        self.result = FetchResult(items=[], failed_page=None, retries=0)

    def load(self) -> Iterator[RawRecord]:
        self.result = fetch_pages(
            self.client,
            self.path,
            page_size=self.page_size,
            tries=self.tries,
        )
        for index, item in enumerate(self.result.items, start=1):
            if isinstance(item, dict):
                yield item
            else:
                yield SourceIssue(
                    source=self.name,
                    record_id=str(index),
                    message="API item must be an object",
                )

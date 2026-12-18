"""Document citations of one Agent answer.

Data handed to the model carries short source ids (`S1`, `S2`, ...) instead of
file names. The model cites the ids; `resolve` then replaces the ones that were
really handed out with the numbers of the source list stored next to the
answer, and drops any other. The model therefore cannot cite a document or a
page it was not given.
"""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.element_source import ElementSource
from app.models.file import UploadedFile
from app.services.data_access import effective_data_branches, unrestricted_data_access
from app.services.element_sources import load_sources

SOURCES_PER_ELEMENT = 3
QUOTES_PER_CITATION = 3

CITATION_INSTRUCTION = (
    "\n\n## Sources (mandatory)\n"
    "Ontology data may carry source ids such as S3: in `sources`, in `_sources` or in square brackets after an "
    "entity or relation. They identify the document passages the data was extracted from.\n"
    "- Every sentence, paragraph and list item that uses ontology data MUST end with the ids of that data in "
    "square brackets, e.g. [S3] or [S3, S7]. This includes entity descriptions and relations, not only "
    "instances. An answer based on ontology data without ids is incomplete.\n"
    "- When a list item or a sentence combines several entities or relations, cite the ids of each of them.\n"
    "- Use only ids present in the data you used; never invent, guess or renumber one. Write no id for a "
    "statement whose data has no source or that does not come from the ontology.\n"
    "- Do not name files or pages and do not list the sources at the end: the application shows the file and "
    "page of every id you cite.\n"
    "- Earlier answers of this conversation are shown without their ids, which were valid only in their own "
    "turn: do not take them as an example.\n"
    "- Before answering, check every paragraph and list item: add the missing ids."
)

# Appended to the question sent to the model, never stored: in a long conversation
# the earlier answers, shown without ids, otherwise teach the model to stop citing.
CITATION_REMINDER = ("\n\n(Mandatory: end every sentence and list item that uses ontology data with its "
                     "source ids, e.g. [S3]. Use only ids present in the data.)")


def with_citation_reminder(messages: list[dict]) -> list[dict]:
    """Copy of `messages` whose last user message ends with the reminder."""
    for index in range(len(messages) - 1, -1, -1):
        if messages[index].get("role") == "user" and isinstance(messages[index].get("content"), str):
            return [*messages[:index], {**messages[index], "content": messages[index]["content"] + CITATION_REMINDER},
                    *messages[index + 1:]]
    return messages


_IDS = r"\[\s*S\d+(?:[\s,;，、–-]+S?\d+)*\s*\]"
_MARKERS = re.compile(rf"([ \t]*)({_IDS}(?:[ \t]*{_IDS})*)")

# Second request when the answer has paragraphs or list items without ids: same
# context and data, the model only adds the missing ids.
CITATION_REVIEW = (
    "Check the answer you just wrote. Add the source ids (e.g. [S3]) at the end of every sentence, paragraph "
    "or list item that uses ontology data with source ids and has none. Use only ids present in the data "
    "above. Change nothing else: same words, same order, same formatting. A statement whose data has no "
    "source id stays without. Reply with the complete answer only."
)
_BLOCKS = re.compile(r"\n\s*\n|\n(?=[ \t]*(?:[-*+]|\d+[.)])[ \t])")
_HEADING = re.compile(r"(?:#.*|(?:\d+[.)]\s*)?\*\*[^*]+\*\*\s*:?)")


def uncited_blocks(answer: str) -> list[str]:
    """Paragraphs and list items without source ids, headings and short lines aside."""
    blocks = (block.strip() for block in _BLOCKS.split(answer or ""))
    return [block for block in blocks
            if len(block) > 40 and not _HEADING.fullmatch(block) and not re.search(_IDS, block)]


def only_ids_added(original: str, revised: str) -> bool:
    """True when `revised` is `original` plus source ids: the review may not
    rewrite the answer."""
    def text(value: str) -> str:
        return "".join(re.sub(_IDS, "", value or "").split())
    return text(original) == text(revised) and len(re.findall(_IDS, revised)) > len(re.findall(_IDS, original))
_NUMBERS = re.compile(r"[ \t]*\[(\d+)\]")


def hide_markers(text: str) -> str:
    """Live preview of an answer whose ids are not resolved yet."""
    return _MARKERS.sub("", text)


def strip_citation_numbers(content: str | None, citations) -> str:
    """An earlier answer without its source numbers, which mean nothing in a
    later turn and would otherwise be imitated by the model."""
    numbers = {c.get("n") for c in citations or [] if isinstance(c, dict)}
    if not content or not numbers:
        return content or ""
    return _NUMBERS.sub(lambda m: "" if int(m.group(1)) in numbers else m.group(0), content)


def without_deleted_files(db: Session, citations_by_message: list) -> None:
    """Drop the link (not the name) of cited files that no longer exist."""
    cited = [c for citations in citations_by_message for c in citations or [] if c.get("file_id")]
    if not cited:
        return
    existing = set(db.execute(select(UploadedFile.id).where(
        UploadedFile.id.in_({c["file_id"] for c in cited}))).scalars())
    for citation in cited:
        if citation["file_id"] not in existing:
            citation["file_id"] = None


class TurnCitations:
    def __init__(self, db: Session, user_id: str | None):
        self._db = db
        self._user_id = user_id
        self._sources: dict[str, dict] = {}
        self._ids: dict[tuple, str] = {}
        self._quotes_visible: dict[str, bool] = {}

    def available(self, ontology_ids: list[str]) -> bool:
        return bool(ontology_ids) and self._db.execute(
            select(ElementSource.id).where(ElementSource.ontology_id.in_(ontology_ids)).limit(1)
        ).first() is not None

    def offered(self) -> bool:
        """Whether this turn handed the model any source id."""
        return bool(self._sources)

    def cite(self, ontology_id: str, kind: str, element_ids) -> dict[str, list[str]]:
        """Source ids of each element that has sources."""
        found = load_sources(self._db, ontology_id, kind, element_ids, SOURCES_PER_ELEMENT)
        return {element_id: list(dict.fromkeys(self._register(row) for row in rows))
                for element_id, rows in found.items()}

    def annotate(self, ontology_id: str | None, payload: dict) -> dict:
        """Copy of a read result whose instances and edges carry `sources`."""
        if not ontology_id or not isinstance(payload, dict):
            return payload
        for collection, key, kind in (("items", "instance_id", "instance"),
                                      ("edges", "edge_id", "instance_relation")):
            rows = payload.get(collection)
            if not isinstance(rows, list):
                continue
            ids = self.cite(ontology_id, kind, [row.get(key) for row in rows])
            if ids:
                payload = {**payload, collection: [
                    {**row, "sources": ids[row.get(key)]} if row.get(key) in ids else row for row in rows]}
        return payload

    def resolve(self, answer: str) -> tuple[str, list[dict]]:
        """(answer with numbered citations, numbered source list)."""
        if not self._sources:
            return answer, []
        citations: list[dict] = []
        by_page: dict[tuple, dict] = {}

        def number(source: dict) -> int:
            key = (source["file_id"] or source["filename"], source["page"])
            citation = by_page.get(key)
            if citation is None:
                citation = {"n": len(citations) + 1, "quotes": [],
                            **{k: source[k] for k in ("ontology_id", "file_id", "filename", "page", "page_kind")}}
                by_page[key] = citation
                citations.append(citation)
            quote = source["quote"]
            if quote and quote not in citation["quotes"] and len(citation["quotes"]) < QUOTES_PER_CITATION:
                citation["quotes"].append(quote)
            return citation["n"]

        def replace(match: re.Match) -> str:
            ids = (f"S{digits}" for digits in re.findall(r"\d+", match.group(2)))
            numbers = dict.fromkeys(number(self._sources[i]) for i in ids if i in self._sources)
            return match.group(1) + "".join(f"[{n}]" for n in numbers) if numbers else ""

        return _MARKERS.sub(replace, answer), citations

    def _register(self, row: ElementSource) -> str:
        quote = row.quote if self._can_quote(row.ontology_id) else None
        key = (row.file_id or row.filename, row.page, quote)
        source_id = self._ids.get(key)
        if source_id is None:
            source_id = self._ids[key] = f"S{len(self._ids) + 1}"
            self._sources[source_id] = {
                "ontology_id": row.ontology_id, "file_id": row.file_id, "filename": row.filename,
                "page": row.page, "page_kind": row.page_kind, "quote": quote,
            }
        return source_id

    def _can_quote(self, ontology_id: str) -> bool:
        # a quote is original text: it may mention fields, rows or entities a
        # restricted data grant hides from this user
        if ontology_id not in self._quotes_visible:
            self._quotes_visible[ontology_id] = unrestricted_data_access(effective_data_branches(
                self._db, user_id=self._user_id, ontology_id=ontology_id, capability="read_instances"))
        return self._quotes_visible[ontology_id]

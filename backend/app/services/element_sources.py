"""Sources of extracted elements: from the quote the model returns to the
stored file and page.

While a run merges duplicates, every extracted item carries its sources in
`SOURCES_KEY`; they are saved once the element has its database id.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from sqlalchemy.orm import Session

from app.models.element_source import ElementSource
from app.services.document_pages import QuoteIndex, document_pages

SOURCES_KEY = "_sources"
QUOTE_KEY = "source_quote"
MAX_STORED_SOURCES = 10
MAX_QUOTE_CHARS = 500
_COLLECTIONS = ("entities", "relations", "instances", "instance_relations")

# Added by the extraction task to every prompt, like CONCEPT_INSTANCE_DIRECTIVE.
SOURCE_QUOTE_DIRECTIVE = """

[SOURCE QUOTES - mandatory]
Add a "source_quote" field to every item of the entities, relations, instances and instance_relations arrays, next to its other fields and never inside properties:
the passage of the document the item comes from, 8 to 30 words, copied character by character in the language of the document.
Never translate, summarize, correct or shorten it: it is searched in the document to find the page.
If no single passage supports the item, use an empty string."""


@dataclass(frozen=True)
class SourceDocument:
    file_id: str
    filename: str
    index: QuoteIndex

    @classmethod
    def from_file(cls, file) -> "SourceDocument":
        return cls(file.id, file.filename, QuoteIndex(document_pages(file)))


def _quotes(value) -> list[str]:
    values = value if isinstance(value, list) else [value]
    return [v.strip() for v in values if isinstance(v, str) and v.strip()]


def merge_quotes(kept: dict, dropped: dict) -> None:
    """Keep the quote of a duplicate that is about to be discarded."""
    quotes = list(dict.fromkeys(_quotes(kept.get(QUOTE_KEY)) + _quotes(dropped.get(QUOTE_KEY))))
    if quotes:
        kept[QUOTE_KEY] = quotes


def merge_sources(kept: dict, dropped: dict) -> None:
    """Keep the sources of a duplicate that is about to be discarded."""
    merged = list(kept.get(SOURCES_KEY) or [])
    merged += [s for s in dropped.get(SOURCES_KEY) or [] if s not in merged]
    if merged:
        kept[SOURCES_KEY] = merged


def attach_sources(result: dict, documents: list[SourceDocument]) -> dict:
    """Replace each item's `source_quote` with its located sources.

    With one document the item certainly comes from it, so the file is cited
    even when the quote is not found (without page). With several, only the
    ones that contain the quote are."""
    for collection in _COLLECTIONS:
        for item in result.get(collection) or []:
            if not isinstance(item, dict):
                continue
            quotes = _quotes(item.pop(QUOTE_KEY, None))
            if isinstance(item.get("properties"), dict):
                quotes += _quotes(item["properties"].pop(QUOTE_KEY, None))
            sources = [source for document in documents for source in _locate(document, quotes)]
            if not sources and len(documents) == 1:
                sources = [_source(documents[0])]
            if sources:
                item[SOURCES_KEY] = sources
    return result


def _locate(document: SourceDocument, quotes: list[str]) -> list[dict]:
    sources = []
    for quote in quotes:
        found, page = document.index.locate(quote)
        if found:
            sources.append(_source(document, quote, page))
    return sources


def _source(document: SourceDocument, quote: str | None = None, page=None) -> dict:
    return {
        "file_id": document.file_id, "filename": document.filename,
        "page": page.number if page else None, "page_kind": page.kind if page else None,
        "quote": quote[:MAX_QUOTE_CHARS] if quote else None,
    }


def save_sources(db: Session, ontology_id: str, sources: dict[tuple[str, str], list[dict]]) -> None:
    """Replace the sources of the given (element_kind, element_id)s. Elements
    this run did not find keep the ones they have."""
    for (kind, element_id), found in sources.items():
        if not found:
            continue
        db.query(ElementSource).filter_by(
            ontology_id=ontology_id, element_kind=kind, element_id=element_id,
        ).delete(synchronize_session=False)
        # a bare file name says nothing once one of its pages is known
        located = {s["file_id"] for s in found if s["quote"]}
        kept = [s for s in found if s["quote"] or s["file_id"] not in located]
        kept.sort(key=lambda s: s["page"] is None)
        for ordinal, source in enumerate(kept[:MAX_STORED_SOURCES]):
            db.add(ElementSource(ontology_id=ontology_id, element_kind=kind, element_id=element_id,
                                 ordinal=ordinal, **source))


def load_sources(db: Session, ontology_id: str, kind: str, element_ids: Iterable[str],
                 limit: int) -> dict[str, list[ElementSource]]:
    """First `limit` sources of each element."""
    ids = sorted({i for i in element_ids if i})
    if not ids:
        return {}
    rows = db.query(ElementSource).filter(
        ElementSource.ontology_id == ontology_id, ElementSource.element_kind == kind,
        ElementSource.element_id.in_(ids), ElementSource.ordinal < limit,
    ).order_by(ElementSource.element_id, ElementSource.ordinal).all()
    by_element: dict[str, list[ElementSource]] = {}
    for row in rows:
        by_element.setdefault(row.element_id, []).append(row)
    return by_element

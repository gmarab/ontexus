"""Pages of an uploaded document, to tell on which one a quote is.

The converted Markdown cannot be trusted for PDF page numbers: conversion
strips the leading form feed of a blank cover, which would shift every page
by one. PDF pages are therefore read from the original file. PowerPoint
slides carry an explicit number in the converted text.
"""
from __future__ import annotations

import logging
import os
import re
import unicodedata
from bisect import bisect_right
from dataclasses import dataclass

logger = logging.getLogger(__name__)

PAGE = "page"
SLIDE = "slide"

_SLIDE_MARKER = re.compile(r"<!--\s*Slide number:\s*(\d+)\s*-->")
_ELLIPSIS = re.compile(r"\.{3,}|…|\[\s*\]")
# Below this a quote matches by accident; below the second one it only tells
# the page when it occurs on a single page (a name, a running header).
_MIN_WEIGHT = 8
_MIN_WEIGHT_REPEATED = 24


@dataclass(frozen=True)
class DocumentPage:
    text: str
    number: int | None = None
    kind: str | None = None


def document_pages(file) -> list[DocumentPage]:
    """Pages or slides of an `UploadedFile`; a single unnumbered page when the
    format has none (Word, text, spreadsheets) or they cannot be read."""
    converted = file.converted_md or ""
    ext = os.path.splitext(file.filename or file.file_path or "")[1].lower()
    if ext == ".pdf":
        try:
            pages = _pdf_pages(file.file_path)
        except Exception:
            logger.warning("cannot read the pages of file %s; citing it without pages", file.id, exc_info=True)
            pages = []
        if any(page.text.strip() for page in pages):
            return pages
    elif ext in (".pptx", ".ppt"):
        parts = _SLIDE_MARKER.split(converted)
        # [before the first marker, number, text, number, text, ...]
        slides = [DocumentPage(text, int(number), SLIDE) for number, text in zip(parts[1::2], parts[2::2])]
        if slides:
            return slides
    return [DocumentPage(converted)]


def _pdf_pages(path: str) -> list[DocumentPage]:
    from pdfminer.high_level import extract_pages

    return [DocumentPage(_layout_text(layout), number, PAGE)
            for number, layout in enumerate(extract_pages(path), start=1)]


def _layout_text(item) -> str:
    from pdfminer.layout import LTContainer, LTText

    if isinstance(item, LTText):
        return item.get_text()
    if isinstance(item, LTContainer):
        return "".join(_layout_text(child) for child in item)
    return ""


def _squash(text: str) -> str:
    """Letters and digits only: spacing, line breaks, hyphenation, bullets and
    typographic variants differ between a quote and the page it comes from."""
    return "".join(ch for ch in unicodedata.normalize("NFKC", text).casefold() if ch.isalnum())


def _weight(squashed: str) -> int:
    # an ideograph says about as much as two or three letters
    return sum(3 if ch >= "\u2e80" else 1 for ch in squashed)


class QuoteIndex:
    """Finds verbatim quotes in the pages of one document."""

    def __init__(self, pages: list[DocumentPage]):
        self._pages = pages
        self._starts: list[int] = []
        parts, offset = [], 0
        for page in pages:
            squashed = _squash(page.text)
            self._starts.append(offset)
            parts.append(squashed)
            offset += len(squashed)
        self._text = "".join(parts)

    def locate(self, quote: str) -> tuple[bool, DocumentPage | None]:
        """(is the quote in the document, page it starts on). The page is None
        when the text does not tell it: it is never guessed."""
        fragments = [part for part in _ELLIPSIS.split(quote) if part.strip()]
        if len(fragments) > 1:
            fragments.sort(key=len, reverse=True)
        for fragment in fragments:
            needle = _squash(fragment)
            weight = _weight(needle)
            if weight < _MIN_WEIGHT:
                continue
            pages = self._pages_with(needle)
            if not pages:
                continue
            if len(pages) > 1 and weight < _MIN_WEIGHT_REPEATED:
                return True, None
            page = self._pages[pages[0]]
            return True, page if page.number is not None else None
        return False, None

    def _pages_with(self, needle: str) -> list[int]:
        found: list[int] = []
        position = self._text.find(needle)
        while position >= 0:
            # blank pages share their start with the next one: take the last
            index = bisect_right(self._starts, position) - 1
            if not found or found[-1] != index:
                found.append(index)
            position = self._text.find(needle, position + 1)
        return found

"""Where an extracted element comes from: file, page and verbatim quote.

`element_id` points to `entities`, `relations`, `entity_instances` or
`entity_instance_relations` depending on `element_kind`, so it has no foreign
key. `page` is NULL when the format has no pages or the quote was not found in
the document. Deleting the file keeps its name here.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ElementSource(Base):
    __tablename__ = "element_sources"
    __table_args__ = (
        CheckConstraint("element_kind IN ('entity', 'relation', 'instance', 'instance_relation')",
                        name="ck_element_sources_element_kind"),
        CheckConstraint("page_kind IN ('page', 'slide')", name="ck_element_sources_page_kind"),
        Index("ix_element_sources_element", "ontology_id", "element_kind", "element_id"),
        Index("ix_element_sources_file_id", "file_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    ontology_id: Mapped[str] = mapped_column(
        String, ForeignKey("ontology_projects.id", ondelete="CASCADE"), nullable=False)
    element_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    element_id: Mapped[str] = mapped_column(String, nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    file_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("uploaded_files.id", ondelete="SET NULL"), nullable=True)
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_kind: Mapped[str | None] = mapped_column(String(10), nullable=True)
    quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

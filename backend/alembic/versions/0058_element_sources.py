"""Document sources of extracted elements and citations of Agent answers.

Revision ID: 0058_element_sources
Revises: 0057_instance_search_index
Create Date: 2026-12-17

Extraction now records the file, page and quote each entity, relation and
instance comes from; an Agent answer stores the sources it cites next to its
text. New table and new nullable column only; no existing data changes.
"""
from alembic import op
import sqlalchemy as sa

revision = "0058_element_sources"
down_revision = "0057_instance_search_index"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "element_sources",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ontology_id", sa.String(),
                  sa.ForeignKey("ontology_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("element_kind", sa.String(20), nullable=False),
        sa.Column("element_id", sa.String(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("file_id", sa.String(),
                  sa.ForeignKey("uploaded_files.id", ondelete="SET NULL"), nullable=True),
        sa.Column("filename", sa.String(500), nullable=False),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("page_kind", sa.String(10), nullable=True),
        sa.Column("quote", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("element_kind IN ('entity', 'relation', 'instance', 'instance_relation')",
                           name="ck_element_sources_element_kind"),
        sa.CheckConstraint("page_kind IN ('page', 'slide')", name="ck_element_sources_page_kind"),
    )
    op.create_index("ix_element_sources_element", "element_sources",
                    ["ontology_id", "element_kind", "element_id"])
    op.create_index("ix_element_sources_file_id", "element_sources", ["file_id"])
    op.add_column("agent_messages", sa.Column("citations", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("agent_messages", "citations")
    op.drop_index("ix_element_sources_file_id", table_name="element_sources")
    op.drop_index("ix_element_sources_element", table_name="element_sources")
    op.drop_table("element_sources")

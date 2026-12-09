"""create catalog tables

Revision ID: 0001_create_catalog_tables
Revises:
Create Date: 2026-12-08 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_create_catalog_tables"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

course_level_enum = postgresql.ENUM("BEG", "INT", "ADV", name="course_level", create_type=False)
course_status_enum = postgresql.ENUM("DRAFT", "REV", "PUB", name="course_status", create_type=False)
lecture_content_type_enum = postgresql.ENUM(
    "VID", "ART", "QUIZ", name="lecture_content_type", create_type=False
)


def upgrade() -> None:
    bind = op.get_bind()
    course_level_enum.create(bind, checkfirst=True)
    course_status_enum.create(bind, checkfirst=True)
    lecture_content_type_enum.create(bind, checkfirst=True)

    op.create_table(
        "categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=140), nullable=False),
        sa.Column(
            "parent_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("categories.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.create_index("ix_categories_slug", "categories", ["slug"], unique=True)
    op.create_index("ix_categories_parent_id", "categories", ["parent_id"], unique=False)

    op.create_table(
        "courses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("instructor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("categories.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("slug", sa.String(length=280), nullable=False),
        sa.Column("subtitle", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("language", sa.String(length=64), nullable=False, server_default="English"),
        sa.Column("price", sa.Numeric(10, 2), nullable=False, server_default="0.00"),
        sa.Column("level", course_level_enum, nullable=False, server_default="BEG"),
        sa.Column("status", course_status_enum, nullable=False, server_default="DRAFT"),
        sa.Column("thumbnail_url", sa.String(length=512), nullable=True),
        sa.Column("review_feedback", sa.Text(), nullable=True),
        sa.Column("avg_rating", sa.Float(), nullable=False, server_default="0"),
        sa.Column("total_students", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_courses_instructor_id", "courses", ["instructor_id"], unique=False)
    op.create_index("ix_courses_category_id", "courses", ["category_id"], unique=False)
    op.create_index("ix_courses_slug", "courses", ["slug"], unique=True)
    op.create_index("ix_courses_status", "courses", ["status"], unique=False)
    op.execute(
        "CREATE INDEX ix_courses_fts ON courses USING GIN ("
        "to_tsvector('english', coalesce(title, '') || ' ' || coalesce(subtitle, '') || ' ' || coalesce(description, ''))"
        ")"
    )

    op.create_table(
        "sections",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "course_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("courses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_sections_course_id", "sections", ["course_id"], unique=False)

    op.create_table(
        "lectures",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "section_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("sections.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column(
            "content_type",
            lecture_content_type_enum,
            nullable=False,
            server_default="VID",
        ),
        sa.Column("article_content", sa.Text(), nullable=True),
        sa.Column("media_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("video_hls_url", sa.String(length=1024), nullable=True),
        sa.Column("duration_sec", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "is_free_preview",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_lectures_section_id", "lectures", ["section_id"], unique=False)
    op.create_index("ix_lectures_media_id", "lectures", ["media_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_lectures_media_id", table_name="lectures")
    op.drop_index("ix_lectures_section_id", table_name="lectures")
    op.drop_table("lectures")

    op.drop_index("ix_sections_course_id", table_name="sections")
    op.drop_table("sections")

    op.execute("DROP INDEX IF EXISTS ix_courses_fts")
    op.drop_index("ix_courses_status", table_name="courses")
    op.drop_index("ix_courses_slug", table_name="courses")
    op.drop_index("ix_courses_category_id", table_name="courses")
    op.drop_index("ix_courses_instructor_id", table_name="courses")
    op.drop_table("courses")

    op.drop_index("ix_categories_parent_id", table_name="categories")
    op.drop_index("ix_categories_slug", table_name="categories")
    op.drop_table("categories")

    bind = op.get_bind()
    lecture_content_type_enum.drop(bind, checkfirst=True)
    course_status_enum.drop(bind, checkfirst=True)
    course_level_enum.drop(bind, checkfirst=True)

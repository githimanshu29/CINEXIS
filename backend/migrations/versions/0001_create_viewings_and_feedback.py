"""create viewings and feedback"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "viewings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=250), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("rating", sa.Double(), nullable=True),
        sa.Column("watched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("status IN ('finished', 'stopped', 'watching')", name="viewing_status"),
        sa.CheckConstraint(
            "rating BETWEEN 1 AND 10 AND rating * 2 = floor(rating * 2)", name="rating_scale"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "viewing_answers",
        sa.Column("viewing_id", sa.Uuid(), nullable=False),
        sa.Column("question_id", sa.String(length=32), nullable=False),
        sa.Column("choices", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("impact", sa.String(length=16), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["viewing_id"], ["viewings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("viewing_id", "question_id"),
    )


def downgrade() -> None:
    op.drop_table("viewing_answers")
    op.drop_table("viewings")

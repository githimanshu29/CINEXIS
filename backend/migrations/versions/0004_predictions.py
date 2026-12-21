"""Preserve the first prediction for each selected film."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "predictions",
        sa.Column("tmdb_id", sa.Integer(), sa.ForeignKey("movies.tmdb_id"), primary_key=True),
        sa.Column(
            "predicted_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.clock_timestamp(),
            nullable=False,
        ),
        sa.Column("profile_version", sa.BigInteger(), nullable=False),
        sa.Column("rules_version", sa.String(16), nullable=False),
        sa.Column("scorer_version", sa.String(16), nullable=False),
        sa.Column("features", postgresql.JSONB(), nullable=False),
        sa.Column("audience", sa.Float()),
        sa.Column("fit", sa.Float()),
        sa.Column("coverage", sa.Float(), nullable=False),
        sa.CheckConstraint("audience BETWEEN 1 AND 10", name="audience_scale"),
        sa.CheckConstraint(
            "fit BETWEEN 0 AND 1 AND coverage BETWEEN 0 AND 1 AND ((coverage = 0) = (fit IS NULL))",
            name="fit_coverage",
        ),
        sa.CheckConstraint("profile_version >= 0", name="prediction_version"),
    )


def downgrade() -> None:
    op.drop_table("predictions")

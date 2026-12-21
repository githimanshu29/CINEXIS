"""Opt-in schedule, unique due slots and explicit exposure events."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("missions", sa.Column("scheduled_for", sa.DateTime(timezone=True)))
    op.create_unique_constraint("mission_slot", "missions", ["scheduled_for"])
    op.create_table(
        "discovery_schedule",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("settings", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("next_run_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("id = 1 AND revision >= 0", name="single_schedule"),
    )
    op.create_table(
        "recommendation_events",
        sa.Column(
            "mission_id",
            sa.Uuid(),
            sa.ForeignKey("missions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("tmdb_id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(12), primary_key=True),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.clock_timestamp(),
        ),
        sa.CheckConstraint(
            "kind IN ('shown','dismissed') AND tmdb_id > 0", name="recommendation_event_kind"
        ),
    )


def downgrade():
    op.drop_table("recommendation_events")
    op.drop_table("discovery_schedule")
    op.drop_constraint("mission_slot", "missions", type_="unique")
    op.drop_column("missions", "scheduled_for")

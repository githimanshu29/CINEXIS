"""Viewing corrections, first display position and private discovery notes."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def event_constraint(kinds):
    op.create_check_constraint(
        "recommendation_event_kind", "recommendation_events", f"kind IN ({kinds}) AND tmdb_id > 0"
    )


def upgrade():
    op.add_column(
        "viewings", sa.Column("revision", sa.Integer(), nullable=False, server_default="1")
    )
    op.add_column("viewings", sa.Column("outcome_updated_at", sa.DateTime(timezone=True)))
    op.add_column(
        "viewings",
        sa.Column("check_in_dismissed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_check_constraint("viewing_revision", "viewings", "revision >= 1")
    op.add_column("recommendation_events", sa.Column("position", sa.Integer()))
    op.drop_constraint("recommendation_event_kind", "recommendation_events", type_="check")
    event_constraint("'shown','dismissed','saved','ignored'")
    op.create_check_constraint(
        "display_position",
        "recommendation_events",
        "position IS NULL OR (kind = 'shown' AND position BETWEEN 1 AND 5)",
    )
    op.create_table(
        "discovery_notes",
        sa.Column(
            "mission_id",
            sa.Uuid(),
            sa.ForeignKey("missions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("tmdb_id", sa.Integer(), primary_key=True),
        sa.Column("viewing_id", sa.Uuid(), sa.ForeignKey("viewings.id")),
        sa.Column("knew_before", sa.Boolean()),
        sa.Column("surprise", sa.String(16)),
        sa.Column("mismatch", sa.String(240)),
        sa.Column("reaction", sa.String(500)),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.clock_timestamp(),
        ),
        sa.UniqueConstraint("viewing_id", name="one_discovery_per_viewing"),
        sa.CheckConstraint("revision >= 1 AND tmdb_id > 0", name="discovery_identity"),
        sa.CheckConstraint(
            "surprise IN ('better','as_expected','worse')", name="discovery_surprise"
        ),
        sa.CheckConstraint(
            "viewing_id IS NOT NULL OR (surprise IS NULL AND mismatch IS NULL AND reaction IS NULL)",
            name="discovery_outcome",
        ),
    )


def downgrade():
    # 0007 cannot represent the new events, viewing edits or attribution.
    op.execute("""DO $$ BEGIN
        IF EXISTS(SELECT 1 FROM recommendation_events
                  WHERE kind IN ('saved','ignored') OR position IS NOT NULL)
        OR EXISTS(SELECT 1 FROM viewings
                  WHERE outcome_updated_at IS NOT NULL OR check_in_dismissed OR revision > 1)
        OR EXISTS(SELECT 1 FROM discovery_notes)
        THEN RAISE EXCEPTION '0007 cannot represent diary data or corrected rating times';
        END IF;
    END $$""")
    op.drop_table("discovery_notes")
    op.drop_constraint("display_position", "recommendation_events", type_="check")
    op.drop_constraint("recommendation_event_kind", "recommendation_events", type_="check")
    event_constraint("'shown','dismissed'")
    op.drop_column("recommendation_events", "position")
    op.drop_constraint("viewing_revision", "viewings", type_="check")
    op.drop_column("viewings", "check_in_dismissed")
    op.drop_column("viewings", "outcome_updated_at")
    op.drop_column("viewings", "revision")

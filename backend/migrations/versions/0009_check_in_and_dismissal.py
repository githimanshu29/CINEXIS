"""Optional scene coordinates and explicit dismissal scope."""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("viewing_answers", sa.Column("minute", sa.Integer()))
    op.add_column("viewing_answers", sa.Column("scene_cue", sa.String(180)))
    op.create_check_constraint("answer_minute", "viewing_answers", "minute BETWEEN 0 AND 1000")
    op.add_column("recommendation_events", sa.Column("reason", sa.String(20)))
    op.create_check_constraint(
        "dismissal_reason",
        "recommendation_events",
        "reason IS NULL OR (kind = 'dismissed' AND reason IN "
        "('wrong_mood','unavailable','already_seen','never_show_again'))",
    )


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS(SELECT 1 FROM viewing_answers WHERE minute IS NOT NULL OR scene_cue IS NOT NULL
          OR question_id IN ('admiration','viewing_context','first_half','turning_point','climax','moment')
          OR (question_id IN ('liked','disliked') AND choices ?| ARRAY['nothing','dialogue','music','cinematography','theme']))
        OR EXISTS(SELECT 1 FROM recommendation_events WHERE reason IS NOT NULL)
        THEN RAISE EXCEPTION '0008 cannot preserve extended check-ins or dismissal scope';
        END IF;
    END $$""")
    op.drop_constraint("dismissal_reason", "recommendation_events", type_="check")
    op.drop_column("recommendation_events", "reason")
    op.drop_constraint("answer_minute", "viewing_answers", type_="check")
    op.drop_column("viewing_answers", "scene_cue")
    op.drop_column("viewing_answers", "minute")

"""Account for free-only model attempts without storing payloads."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "llm_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("provider", sa.String(16), nullable=False),
        sa.Column("model", sa.String(64), nullable=False),
        sa.Column(
            "reserved_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.clock_timestamp(),
        ),
        sa.Column("reason", sa.String(16), nullable=False),
        sa.Column("prompt_version", sa.String(16), nullable=False),
        sa.Column("schema_version", sa.String(16), nullable=False),
        sa.Column("outcome", sa.String(32), nullable=False, server_default="reserved"),
        sa.Column("elapsed_ms", sa.Integer()),
        sa.Column("input_tokens", sa.Integer()),
        sa.Column("output_tokens", sa.Integer()),
        sa.Column("cooldown_until", sa.DateTime(timezone=True)),
        sa.CheckConstraint("provider IN ('gemini','groq')", name="live_provider"),
        sa.CheckConstraint(
            "elapsed_ms >= 0 AND input_tokens >= 0 AND output_tokens >= 0", name="usage_nonnegative"
        ),
    )
    op.create_index("ix_llm_provider_time", "llm_attempts", ["provider", "reserved_at"])


def downgrade() -> None:
    op.drop_table("llm_attempts")

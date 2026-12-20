"""Version personal feedback and remember per-dimension corrections and forget boundaries."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    profile = op.create_table(
        "profile_state",
        sa.Column("id", sa.SmallInteger(), primary_key=True, autoincrement=False),
        sa.Column("version", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("overrides", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("forgotten_through", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.CheckConstraint("id = 1", name="one_local_profile"),
    )
    op.bulk_insert(profile, [{"id": 1}])
    # Existing answers belong to the initial profile and remain eligible until forgotten.
    op.add_column(
        "viewing_answers",
        sa.Column("created_version", sa.BigInteger(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("viewing_answers", "created_version")
    op.drop_table("profile_state")

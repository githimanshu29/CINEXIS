"""Link new viewings to explicitly selected TMDB identities. Keep historical titles."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "movies",
        sa.Column("tmdb_id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("title", sa.String(250), nullable=False),
        sa.Column("release_year", sa.Integer()),
        sa.Column(
            "verified_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.add_column("viewings", sa.Column("tmdb_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_viewings_tmdb_id", "viewings", "movies", ["tmdb_id"], ["tmdb_id"])
    op.create_index("ix_viewings_tmdb_id", "viewings", ["tmdb_id"])


def downgrade() -> None:
    op.drop_index("ix_viewings_tmdb_id", table_name="viewings")
    op.drop_constraint("fk_viewings_tmdb_id", "viewings", type_="foreignkey")
    op.drop_column("viewings", "tmdb_id")
    op.drop_table("movies")

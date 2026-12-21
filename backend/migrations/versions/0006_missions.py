"""Manual missions and the LangGraph PostgresSaver storage contract v0-9."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "missions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("spec", postgresql.JSONB(), nullable=False),
        sa.Column("graph_version", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("catalogue_calls", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.clock_timestamp(),
            nullable=False,
        ),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("report", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("reason", sa.String(64)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "status IN ('running','paused','retryable','completed','cancelled','failed')",
            name="mission_status",
        ),
        sa.CheckConstraint(
            "attempts BETWEEN 1 AND 3 AND catalogue_calls BETWEEN 0 AND 12", name="mission_limits"
        ),
    )
    # Freeze the schema for the locked saver. Never adopt or drop a pre-existing table.
    op.create_table(
        "checkpoint_migrations", sa.Column("v", sa.Integer(), primary_key=True, autoincrement=False)
    )
    for table, keys, columns in [
        (
            "checkpoints",
            ["checkpoint_id"],
            [
                sa.Column("parent_checkpoint_id", sa.Text()),
                sa.Column("type", sa.Text()),
                sa.Column("checkpoint", postgresql.JSONB(), nullable=False),
                sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default="{}"),
            ],
        ),
        (
            "checkpoint_blobs",
            ["channel", "version"],
            [sa.Column("type", sa.Text(), nullable=False), sa.Column("blob", sa.LargeBinary())],
        ),
        (
            "checkpoint_writes",
            ["checkpoint_id", "task_id", "idx"],
            [
                sa.Column("channel", sa.Text(), nullable=False),
                sa.Column("type", sa.Text()),
                sa.Column("blob", sa.LargeBinary(), nullable=False),
                sa.Column("task_path", sa.Text(), nullable=False, server_default=""),
            ],
        ),
    ]:
        op.create_table(
            table,
            sa.Column("thread_id", sa.Text(), primary_key=True),
            sa.Column("checkpoint_ns", sa.Text(), primary_key=True, server_default=""),
            *(
                sa.Column(k, sa.Integer() if k == "idx" else sa.Text(), primary_key=True)
                for k in keys
            ),
            *columns,
        )
        op.create_index(table + "_thread_id_idx", table, ["thread_id"])
    op.execute("INSERT INTO checkpoint_migrations(v) SELECT generate_series(0,9)")


def downgrade() -> None:
    for table in (
        "checkpoint_writes",
        "checkpoint_blobs",
        "checkpoints",
        "checkpoint_migrations",
        "missions",
    ):
        op.drop_table(table)

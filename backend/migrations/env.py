from alembic import context

from app.config.database import Settings, build_engine, postgres_url
from app.models import (  # noqa: F401 -- register all mapped tables before comparing schemas
    diary_model,
    gateway_model,
    mission_model,
    prediction_model,
    profile_model,
    schedule_model,
    viewing_model,
)
from app.models.base import Base

settings = Settings()


def include_name(name, type_, parent_names):
    # LangGraph's tables have a separate vendor schema, versioned by our migration.
    return type_ != "table" or name not in {
        "checkpoint_migrations",
        "checkpoints",
        "checkpoint_blobs",
        "checkpoint_writes",
    }


url = settings.migration_database_url or settings.database_url
if url is None:
    raise RuntimeError("Set MIGRATION_DATABASE_URL or DATABASE_URL in backend/.env")

if context.is_offline_mode():
    context.configure(url=postgres_url(url), target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = build_engine(url)
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection, target_metadata=Base.metadata, include_name=include_name
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()

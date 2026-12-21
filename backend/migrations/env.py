from alembic import context

from app.config.database import Settings, build_engine, postgres_url
from app.models import gateway_model, prediction_model, profile_model, viewing_model  # noqa: F401 -- register mapped tables
from app.models.base import Base

settings = Settings()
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
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()

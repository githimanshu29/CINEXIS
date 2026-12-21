"""Run a due check once, or poll locally while the computer is awake."""

import argparse
import time

from sqlalchemy.orm import Session

from app.config.database import Settings, build_engine
from app.services.schedule_service import tick
from app.services.tmdb import TmdbClient


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--watch", action="store_true", help="Check every minute until interrupted."
    )
    args = parser.parse_args()
    settings = Settings()
    if settings.database_url is None:
        parser.error("Configure DATABASE_URL first")
    engine = build_engine(settings.database_url)
    client = TmdbClient(settings.tmdb_read_access_token)
    try:
        while True:
            try:
                with Session(engine) as session:
                    run = tick(session, client, settings)
                print(f"{run.id} {run.status}" if run else "No scheduled work due", flush=True)
                if not args.watch:
                    return int(run is not None and run.status in {"retryable", "failed"})
            except Exception as exc:
                # Avoid dumping database URLs, credentials, or user data to scheduler logs.
                print(f"Scheduled check failed ({type(exc).__name__})", flush=True)
                if not args.watch:
                    return 1
            time.sleep(60)
    except KeyboardInterrupt:
        return 0
    finally:
        client.close()
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())

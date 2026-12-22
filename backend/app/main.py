from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.exc import TimeoutError as PoolTimeout

from app.config.database import Settings, build_engine
from app.repositories.mission_repository import MissingMission, MissionConflict
from app.repositories.profile_repository import StaleProfile
from app.routes import (
    autonomy_routes,
    diary_routes,
    gateway_routes,
    health_routes,
    mission_routes,
    movie_routes,
    prediction_routes,
    profile_routes,
    viewing_routes,
)
from app.services.tmdb import CatalogueError, TmdbClient


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        config = settings or Settings()
        engine = build_engine(config.database_url) if config.database_url else None
        app.state.engine = engine
        app.state.settings = config
        app.state.tmdb = TmdbClient(config.tmdb_read_access_token)
        try:
            yield
        finally:
            app.state.tmdb.close()
            if engine is not None:
                engine.dispose()

    api = FastAPI(
        title="CINEXIS",
        version="0.16.0",
        description="This product uses the TMDB API but is not endorsed or certified by TMDB.",
        lifespan=lifespan,
    )

    @api.exception_handler(StaleProfile)
    async def stale_profile(request: Request, exc: StaleProfile):
        return JSONResponse(
            status_code=409, content={"detail": "Profile changed. Reload /profile before editing."}
        )

    @api.exception_handler(MissingMission)
    async def missing_mission(request: Request, exc: MissingMission):
        return JSONResponse(status_code=404, content={"detail": "Mission not found"})

    @api.exception_handler(MissionConflict)
    async def conflicting_mission(request: Request, exc: MissionConflict):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @api.exception_handler(CatalogueError)
    async def catalogue_error(request: Request, exc: CatalogueError):
        return JSONResponse(status_code=exc.status, content={"detail": str(exc)})

    @api.get("/", include_in_schema=False)
    async def open_docs() -> RedirectResponse:
        return RedirectResponse(url="/docs")

    @api.exception_handler(OperationalError)
    @api.exception_handler(PoolTimeout)
    async def unavailable(request: Request, exc: Exception):
        return JSONResponse(status_code=503, content={"detail": "Database unavailable"})

    @api.exception_handler(ProgrammingError)
    async def query_error(request: Request, exc: ProgrammingError):
        if getattr(exc.orig, "sqlstate", None) in {"42P01", "42703"}:
            return JSONResponse(status_code=503, content={"detail": "Database migration required"})
        raise exc

    api.include_router(health_routes.router)
    api.include_router(movie_routes.router)
    api.include_router(viewing_routes.router)
    api.include_router(profile_routes.router)
    api.include_router(prediction_routes.router)
    api.include_router(gateway_routes.router)
    api.include_router(mission_routes.router)
    api.include_router(autonomy_routes.router)
    api.include_router(diary_routes.router)
    return api


app = create_app()

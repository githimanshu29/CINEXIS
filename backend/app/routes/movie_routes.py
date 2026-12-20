from fastapi import APIRouter, Response

from app.controllers import movie_controller as controller

router = APIRouter(prefix="/movies", tags=["Movie catalogue"])
router.get("/search")(controller.search_movies)


@router.get("/placeholder.svg", include_in_schema=False)
def placeholder() -> Response:
    return Response(
        content="""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 750">
        <rect width="500" height="750" fill="#181824"/>
        <text x="250" y="375" text-anchor="middle" fill="#e2e2ee"
              font-family="sans-serif" font-size="26">Poster unavailable</text></svg>""",
        media_type="image/svg+xml",
    )


router.get("/{tmdb_id}")(controller.movie_details)

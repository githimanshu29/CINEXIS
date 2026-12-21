"""Self-authored snapshot cinema-1. Frozen separately from the evolving Swagger fixture."""

from app.schemas.mission_schema import Film
from app.services.discovery_catalogue import FixtureCatalogue


def film(key, title, year, language, runtime, thriller, sci_fi, votes, keywords):
    return Film(
        tmdb_id=key,
        title=title,
        year=year,
        language=language,
        runtime=runtime,
        thriller=thriller,
        sci_fi=sci_fi,
        votes=votes,
        keywords=keywords,
    )


class Snapshot(FixtureCatalogue):
    observations = []
    films = {
        f.tmdb_id: f
        for f in [
            film(
                301,
                "Glass Ledger",
                2007,
                "ko",
                108,
                True,
                True,
                12,
                {"11": "detective", "21": "time travel"},
            ),
            film(302, "Last Platform", 2014, "en", 115, True, False, 800, {"12": "investigation"}),
            film(303, "A Long Night", 2010, "en", 142, True, True, 1300, {"22": "alien invasion"}),
            film(
                304,
                "Quiet Streets",
                2009,
                "ko",
                99,
                False,
                True,
                300,
                {"23": "friendship", "24": "dystopia"},
            ),
            film(305, "Static", 2002, "ko", 95, True, False, 100, {}),
            film(306, "Missing Reel", None, "en", None, False, True, None, {}),
            film(
                307, "The Copper Key", 2005, "en", 89, True, False, 20, {"25": "private detective"}
            ),
            film(
                308,
                "An Orbit Apart",
                2006,
                "en",
                94,
                False,
                True,
                75,
                {"26": "love story", "27": "first contact"},
            ),
            film(309, "Window Seat", 2008, "ko", 92, False, False, 5, {}),
        ]
    }

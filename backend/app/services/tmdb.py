"""Server-side TMDB v3 reads. Never return raw provider bodies or credentials."""

from threading import Lock
from time import monotonic, sleep
from typing import Annotated

import httpx2
from fastapi import Depends, Request
from pydantic import SecretStr


class CatalogueError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status


class TmdbClient:
    def __init__(self, token: SecretStr | None, *, transport=None):
        self._token = token
        self._http = httpx2.Client(
            base_url="https://api.themoviedb.org/3/",
            timeout=httpx2.Timeout(6.0, connect=3.0),
            follow_redirects=False,
            transport=transport,
        )
        self._images: dict = {}
        self._refresh_at = 0.0
        self._lock = Lock()

    def close(self) -> None:
        self._http.close()

    def get(self, path: str, *, retry: bool = True, **params) -> dict:
        token = self._token.get_secret_value().strip() if self._token else ""
        if not token:
            raise CatalogueError(503, "Set TMDB_READ_ACCESS_TOKEN to enable movie lookup")
        if not token.isascii() or not token.isprintable() or " " in token:
            raise CatalogueError(503, "Check the TMDB read access token")
        # One retry for a dropped connection on these read-only requests.
        # Timeouts and HTTP responses (including 401 and 429) do not retry.
        for attempt in range(2):
            try:
                response = self._http.get(
                    path, params=params, headers={"Authorization": f"Bearer {token}"}
                )
                break
            except httpx2.TimeoutException:
                raise CatalogueError(504, "TMDB timed out") from None
            except httpx2.HTTPError as exc:
                if (
                    not retry
                    or attempt
                    or not isinstance(exc, (httpx2.NetworkError, httpx2.RemoteProtocolError))
                ):
                    raise CatalogueError(502, "TMDB is unreachable") from None
                sleep(0.2)

        if response.status_code == 404:
            raise CatalogueError(404, "Movie not found")
        if response.status_code in {401, 403}:
            raise CatalogueError(503, "Check the TMDB read access token")
        if response.status_code == 429:
            raise CatalogueError(429, "TMDB request limit reached. Try again later.")
        if response.status_code != 200:
            raise CatalogueError(502, "TMDB request failed")
        try:
            payload = response.json()
        except ValueError:
            raise CatalogueError(502, "Invalid TMDB response") from None
        if not isinstance(payload, dict):
            raise CatalogueError(502, "Invalid TMDB response")
        return payload

    @property
    def needs_image_config(self) -> bool:
        return monotonic() >= self._refresh_at

    def image_config(self, *, before_call=None) -> dict:
        """Cache only CDN settings. An artwork outage must not block film identification."""
        with self._lock:
            if monotonic() >= self._refresh_at:
                if before_call:
                    before_call()
                try:
                    images = self.get("configuration", retry=before_call is None).get("images")
                except CatalogueError:
                    images = None
                if isinstance(images, dict):
                    self._images = images
                    self._refresh_at = monotonic() + 86400
                else:
                    self._refresh_at = monotonic() + 60
            return self._images


def get_catalogue(request: Request) -> TmdbClient:
    return request.app.state.tmdb


Catalogue = Annotated[TmdbClient, Depends(get_catalogue)]

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, computed_field, model_validator

from app.memory.dimensions import DIMENSIONS
from app.schemas.gateway_schema import BriefRequest, RouteResult
from app.schemas.movie_schema import Title
from app.schemas.profile_schema import Dimension, PreviewRequest
from app.schemas.scoring_schema import Candidate, FilmId
from app.schemas.viewing_schema import Input

Year = Annotated[int, Field(strict=True, ge=1880, le=2200)]
Language = Annotated[str, Field(pattern=r"^[a-z]{2}$")]
Runtime = Annotated[int, Field(strict=True, ge=1, le=1000)]
Intent = Literal["filters", "thriller", "investigation", "specialists", "brief"]
Agent = Literal["thriller", "sci_fi", "hidden_gems"]
Focus = Literal["speculation", "relationships", "world_building", "spectacle"]
Status = Literal["running", "paused", "retryable", "completed", "cancelled", "failed"]


class TemporaryContext(Input):
    preferences: dict[Dimension, str] = Field(min_length=1, max_length=5)
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def valid_levels(self) -> Self:
        for dimension, choice in self.preferences.items():
            if choice not in DIMENSIONS[dimension][1]:
                raise ValueError(f"Unknown context level for {dimension}")
        return self


class Criteria(Input):
    diversify_languages: bool = Field(default=False, strict=True)
    intent: Intent = "thriller"
    routing: BriefRequest | None = None
    agents: list[Agent] | None = Field(default=None, min_length=1, max_length=3)
    sci_fi_focus: Focus | None = None
    context: TemporaryContext | None = None
    year_from: Year | None = None
    year_to: Year | None = None
    original_language: Language | None = None
    origin_country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    max_runtime: Runtime | None = None
    exclude: list[FilmId] = Field(default_factory=list, max_length=500)
    limit: int = Field(default=5, strict=True, ge=1, le=5)

    @model_validator(mode="before")
    @classmethod
    def infer_selection(cls, data):
        if isinstance(data, dict) and data.get("routing") is not None and "intent" not in data:
            return {**data, "intent": "brief"}
        if isinstance(data, dict) and data.get("agents") is not None and "intent" not in data:
            return {**data, "intent": "specialists"}
        return data

    @property
    def selected(self) -> list[Agent]:
        if self.agents:
            return self.agents
        return [] if self.intent in ("filters", "brief") else ["thriller"]

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if (self.intent == "brief") != (self.routing is not None):
            raise ValueError("Use routing only with the brief intent")
        if self.routing and (self.agents or self.sci_fi_focus):
            raise ValueError("Choose a brief or explicit specialists, never both")
        if self.agents:
            self.agents = sorted(self.agents)
        if self.intent == "specialists" and not self.agents:
            raise ValueError("Select at least one specialist")
        if self.intent == "filters" and self.agents:
            raise ValueError("Filters bypass specialists. Remove agents or change intent.")
        if len(set(self.selected)) != len(self.selected):
            raise ValueError("Select each specialist only once")
        if self.intent in ("thriller", "investigation") and "thriller" not in self.selected:
            raise ValueError("This intent requires the thriller specialist")
        if self.sci_fi_focus and "sci_fi" not in self.selected:
            raise ValueError("A sci_fi_focus requires the sci_fi specialist")
        if self.year_from and self.year_to and self.year_from > self.year_to:
            raise ValueError("year_from exceeds year_to")
        return self


class MissionTemplate(Criteria):
    signals_region: str | None = Field(
        default=None,
        pattern=r"^[A-Z]{2}$",
        description="Optional region for now playing. Also include the global daily trending feed.",
    )
    observations: list[Candidate] = Field(
        default_factory=list,
        max_length=50,
        description="Optional self-authored features keyed to verified results. Never sent to TMDB.",
    )

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if len({film.tmdb_id for film in self.observations}) != len(self.observations):
            raise ValueError("Supply observations once per movie")
        return self


class MissionCreate(MissionTemplate):
    id: UUID = Field(default_factory=uuid4, description="Reuse this ID on a retry.")
    pause_after_search: bool = Field(default=False, strict=True)


class MissionPreview(Criteria):
    @model_validator(mode="after")
    def offline_only(self) -> Self:
        if self.routing and self.routing.use_model:
            raise ValueError("Preview is local. Omit use_model to try the default route.")
        return self

    history: PreviewRequest = Field(default_factory=lambda: PreviewRequest(viewings=[]))
    seen: list[FilmId] = Field(default_factory=list, max_length=500)
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "intent": "investigation",
                    "max_runtime": 120,
                    "history": {
                        "viewings": [
                            {"status": "finished", "answers": {"pacing": {"choices": ["slow"]}}}
                        ]
                    },
                },
                {
                    "agents": ["thriller", "sci_fi", "hidden_gems"],
                    "max_runtime": 120,
                    "history": {
                        "viewings": [
                            {"status": "finished", "answers": {"pacing": {"choices": ["slow"]}}}
                        ]
                    },
                },
            ]
        }
    )


class Film(Input):
    tmdb_id: FilmId
    title: Title
    year: Year | None
    language: Language | None
    runtime: Runtime | None
    thriller: bool = Field(strict=True)
    sci_fi: bool = Field(default=False, strict=True)
    votes: int | None = Field(default=None, strict=True, ge=1)
    keywords: dict[str, str]
    countries: list[str] = Field(default_factory=list)
    poster_path: str | None = None


class Nomination(Input):
    model_config = ConfigDict(revalidate_instances="always")
    tmdb_id: FilmId
    evidence: list[str]


class Step(BaseModel):
    node: str
    action: str
    tmdb_id: int | None = None
    elapsed_ms: int


class Recognition(BaseModel):
    votes: int
    median_votes: float
    pool_size: int
    reference: Literal["inspected_matches_with_positive_votes"] = (
        "inspected_matches_with_positive_votes"
    )


class Match(BaseModel):
    dimension: Dimension
    preference_status: str
    has_contradiction: bool
    preference_reliability: float
    film_reliability: float
    weight: float
    compatibility: float
    weighted_match: float


class Card(BaseModel):
    rank_before_diversity: int | None = None
    poster_url: str = "/movies/placeholder.svg"
    poster_is_placeholder: bool = True
    countries: list[str] = Field(default_factory=list)
    tmdb_id: int
    title: str
    year: int | None
    language: str | None
    runtime: int | None
    evidence: list[str]
    contributors: dict[Agent, list[str]] = Field(default_factory=dict)
    recognition: Recognition | None = None
    sci_fi_signals: dict[Focus, list[str]] = Field(default_factory=dict)
    contributions: list[Match] = Field(default_factory=list)
    skipped: dict[Dimension, str] = Field(default_factory=dict)
    fit: float | None
    coverage: float
    basis: str
    explanation: str
    unknown: list[str]
    caution: str | None

    @computed_field
    @property
    def fit_label(self) -> Literal["unknown", "matches_known", "mixed", "opposite_known"]:
        if self.fit is None:
            return "unknown"
        if self.fit == 1:
            return "matches_known"
        return "opposite_known" if self.fit == 0 else "mixed"


class Failure(BaseModel):
    attempt: int
    node: str
    reason: str


class Signal(BaseModel):
    feed: Literal["trending", "now_playing"]
    region: str | None
    retrieved_at: datetime | None
    status: Literal["available", "unavailable", "stale"]
    matches: list[int] = Field(default_factory=list)


class MissionView(BaseModel):
    shortfall: int | None = None
    routing: RouteResult | None = None
    scheduled_for: datetime | None = None
    signals: list[Signal] = Field(default_factory=list)
    id: UUID | None
    source: Literal["fixture", "tmdb"]
    status: Status
    graph_version: str
    specialist_version: str | None = None
    rules_version: str | None = None
    scorer_version: str | None = None
    branch: Literal["thriller", "direct", "specialists"] | None = None
    selected_agents: list[Agent] = Field(default_factory=list)
    specialist_versions: dict[Agent, str] = Field(default_factory=dict)
    context_status: Literal["absent", "expired", "active"] | None = None
    context_checked_at: datetime | None = None
    attempts: int
    catalogue_calls: int
    trace: list[Step]
    failures: list[Failure] = Field(default_factory=list)
    rejected: dict[int, str]
    results: list[Card]
    reason: str | None
    profile_version: int | None = None
    created_at: datetime | None = None
    completed_at: datetime | None = None


class RunSummary(BaseModel):
    id: UUID
    created_at: datetime
    scheduled_for: datetime | None
    intent: Intent
    status: Status
    reason: str | None
    catalogue_calls: int
    result_count: int
    selected_agents: list[Agent]
    routing_mode: str | None
    model_attempts: int


class SavedCard(BaseModel):
    mission_id: UUID
    saved_at: datetime
    card: Card


class Replacement(Input):
    id: UUID = Field(description="New UUID for the replacement. Reuse it for retries.")
    replace_tmdb_id: FilmId | None = None


class ShelfCard(Card):
    mission_id: UUID
    position: int
    shown: bool
    saved: bool
    signals: list[Signal]


class Shelf(BaseModel):
    id: UUID
    completed_at: datetime
    selected_agents: list[Agent]
    context_status: str | None
    limit: int
    hidden_count: int
    rejected: dict[int, str]
    signals: list[Signal]
    results: list[ShelfCard]


class Discovery(BaseModel):
    manual: Shelf | None
    scheduled: Shelf | None

from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.viewing_schema import Input


class Provider(StrEnum):
    GEMINI = "gemini"
    GROQ = "groq"
    DEEPSEEK = "deepseek"


class Case(StrEnum):
    MYSTERY = "locked_room"
    SPACE = "first_contact"
    RARE = "overlooked"
    DIRECT = "exact_filter"
    PRIVATE = "private_context"


class RouteRequest(Input):
    case: Case = Case.MYSTERY
    provider: Provider | None = None
    use_model: bool = Field(default=False, strict=True)


class GatewayPreview(Input):
    case: Case = Case.MYSTERY
    provider: Provider = Provider.GEMINI
    scenario: Literal[
        "success", "invalid_json", "unsupported", "refusal", "rate_limit", "exhausted", "transient"
    ] = "success"


class Recommendation(Input):
    tool: Literal["thriller", "sci_fi", "hidden_gems"]
    evidence: Literal["investigation", "speculation", "low_awareness"]


class Brief(StrEnum):
    SIGNAL = "signal_mystery"
    ARCHIVE = "forgotten_case"
    ORBIT = "lost_transmission"


class BriefRequest(Input):
    brief: Brief
    use_model: bool = Field(default=False, strict=True)
    provider: Provider | None = None


class BriefOption(BaseModel):
    brief: Brief
    description: str
    default: Recommendation
    alternative: Recommendation


class Usage(BaseModel):
    input_tokens: int | None = Field(default=None, strict=True, ge=0)
    output_tokens: int | None = Field(default=None, strict=True, ge=0)


PROMPT_VERSION = "route-1"
DISCOVERY_PROMPT = "discovery-1"
SCHEMA_VERSION = "choice-1"


class AttemptTrace(BaseModel):
    id: UUID
    provider: Provider
    model: str
    reason: Literal["requested", "auto", "retry", "fallback"]
    prompt_version: str = PROMPT_VERSION
    schema_version: str = SCHEMA_VERSION
    outcome: Literal[
        "success",
        "invalid_response",
        "refused",
        "rate_limited",
        "timeout",
        "unavailable",
        "rejected",
    ]
    elapsed_ms: int
    usage: Usage
    retry_after_seconds: int | None = None


class RouteResult(BaseModel):
    mode: Literal["local", "degraded", "fixture", "live"]
    tool: Literal["direct_search", "thriller", "sci_fi", "hidden_gems"]
    evidence: str
    simulated: bool
    attempts: list[AttemptTrace]
    skipped: dict[Provider, str]
    reason: str


class ProviderStatus(BaseModel):
    provider: Provider
    model: str
    state: str
    task: Literal["synthetic_routing"] = "synthetic_routing"
    minute_limit: int
    daily_limit: int
    max_attempts: int

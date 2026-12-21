"""Bounded routing over server-owned fictional briefs. Only typed choices leave this layer."""

import asyncio
import random
from time import monotonic
from uuid import uuid4

from pydantic import SecretStr
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.config.database import Settings
from app.llm.fixtures import fixture_transport
from app.llm.providers import MODELS, Reply, invoke
from app.repositories import gateway_repository as ledger
from app.schemas.gateway_schema import (
    DISCOVERY_PROMPT,
    PROMPT_VERSION,
    AttemptTrace,
    Brief,
    BriefOption,
    BriefRequest,
    Case,
    GatewayPreview,
    Provider,
    ProviderStatus,
    Recommendation,
    RouteRequest,
    RouteResult,
    Usage,
)

# Only these server-owned strings can reach a provider. Private and exact cases bypass this map.
BRIEFS = {
    Case.MYSTERY: (
        "A locked room. Follow a detective reconstructing a crime.",
        Recommendation(tool="thriller", evidence="investigation"),
    ),
    Case.SPACE: (
        "Two researchers decipher a signal from another civilization.",
        Recommendation(tool="sci_fi", evidence="speculation"),
    ),
    Case.RARE: (
        "Find lesser-known films overlooked by a mainstream audience.",
        Recommendation(tool="hidden_gems", evidence="low_awareness"),
    ),
}
INSTRUCTIONS = (
    "Classify the fictional cinema brief. Respond only with a JSON object with two fields, tool and evidence. "
    "Use thriller for investigation, sci_fi for speculation, hidden_gems for low_awareness. "
    'Example format: {"tool":"sci_fi","evidence":"speculation"}. Brief: '
)
DEADLINE = 15.0

INVESTIGATE = BRIEFS[Case.MYSTERY][1]
SPECULATE = BRIEFS[Case.SPACE][1]
OVERLOOKED = BRIEFS[Case.RARE][1]
DISCOVERY = {
    item.brief: item
    for item in (
        BriefOption(
            brief=Brief.SIGNAL,
            description="A detective follows a radio signal to solve a disappearance. The signal arrives from tomorrow.",
            default=INVESTIGATE,
            alternative=SPECULATE,
        ),
        BriefOption(
            brief=Brief.ARCHIVE,
            description="An overlooked film about an archivist reopening an unsolved crime. The investigation drives the story.",
            default=OVERLOOKED,
            alternative=INVESTIGATE,
        ),
        BriefOption(
            brief=Brief.ORBIT,
            description="An obscure first-contact story about two astronomers. Rediscovering a forgotten film matters most.",
            default=SPECULATE,
            alternative=OVERLOOKED,
        ),
    )
}


def local_choice(data: BriefRequest, *, failure: str | None = None) -> RouteResult:
    choice = DISCOVERY[data.brief].default
    return RouteResult(
        mode="degraded" if failure else "local",
        reason=failure or "local_requested",
        simulated=False,
        attempts=[],
        skipped={},
        **choice.model_dump(),
    )


def status(settings: Settings, engine: Engine | None) -> list[ProviderStatus]:
    result = []
    for provider, model in MODELS.items():
        state = "eligible"
        if provider == Provider.DEEPSEEK:
            state = "fixture_only"
        elif not getattr(settings, f"{provider}_free_only"):
            state = "free_only_unconfirmed"
        elif getattr(settings, f"{provider}_model") != model:
            state = "model_not_allowed"
        elif not getattr(settings, f"{provider}_api_key"):
            state = "missing_key"
        elif not settings.llm_daily_limit or not settings.llm_minute_limit:
            state = "quota_disabled"
        elif engine is None:
            state = "ledger_unavailable"
        result.append(
            ProviderStatus(
                provider=provider,
                model=model,
                state=state,
                minute_limit=settings.llm_minute_limit,
                daily_limit=settings.llm_daily_limit,
                max_attempts=settings.llm_max_attempts,
            )
        )
    return result


async def route(
    data: RouteRequest | GatewayPreview | BriefRequest, settings: Settings, engine: Engine | None
) -> RouteResult:
    simulated = isinstance(data, GatewayPreview)
    discovery = isinstance(data, BriefRequest)
    attempts = []
    skipped = {}
    answer = None

    def result(mode, reason):
        return RouteResult(
            mode=mode,
            tool=answer.tool if answer else "direct_search",
            evidence=answer.evidence if answer else data.case.value,
            simulated=simulated,
            attempts=attempts,
            skipped=skipped,
            reason=reason,
        )

    if discovery:
        option = DISCOVERY[data.brief]
        answer = option.default
        allowed = (option.default, option.alternative)
        prompt = (
            "Choose the single most useful search strategy for this fictional cinema brief. "
            "Investigation means detective work, speculation means science fiction, "
            "low_awareness means lesser-known films. Return exactly one of these JSON objects: "
            f"{answer.model_dump_json()} or {option.alternative.model_dump_json()}. "
            f"Brief: {option.description}"
        )
        version = DISCOVERY_PROMPT
    else:
        if data.case not in BRIEFS:
            return result("local", data.case.value)
        brief, answer = BRIEFS[data.case]
        allowed = answer
        prompt = INSTRUCTIONS + brief
        version = PROMPT_VERSION
    if not simulated and not data.use_model:
        return result("local", "local_requested")
    deadline = monotonic() + DEADLINE
    limit = 1 if discovery else 2 if simulated else settings.llm_max_attempts
    for option in status(settings, engine):
        provider = option.provider
        if data.provider is not None and provider != data.provider:
            continue
        if simulated:
            if data.scenario == "exhausted":
                skipped[provider] = "quota_exhausted"
                continue
            key = SecretStr("fixture")
        elif option.state != "eligible":
            skipped[provider] = option.state
            continue
        else:
            key = getattr(settings, f"{provider}_api_key")
        reason = "fallback" if attempts else "requested" if data.provider else "auto"
        while len(attempts) < limit:
            if monotonic() >= deadline:
                return result("degraded", "deadline")
            attempt_id = uuid4()
            if not simulated:
                try:
                    blocked = await asyncio.to_thread(
                        ledger.reserve, engine, option, attempt_id, reason, version
                    )
                except SQLAlchemyError:
                    return result("degraded", "ledger_unavailable")
                if blocked:
                    skipped[provider] = blocked
                    break
            transport = (
                fixture_transport(provider, data.scenario, answer, len(attempts) + 1)
                if simulated
                else None
            )
            start = monotonic()
            try:
                async with asyncio.timeout(max(0, deadline - start)):
                    reply = await invoke(provider, key, prompt, allowed, transport=transport)
            except TimeoutError:
                reply = Reply("timeout", Usage())
            if discovery and reply.choice is not None and reply.choice not in allowed:
                reply = Reply("invalid_response", reply.usage)
            trace = AttemptTrace(
                id=attempt_id,
                provider=provider,
                model=option.model,
                reason=reason,
                prompt_version=version,
                outcome=reply.outcome,
                elapsed_ms=int((monotonic() - start) * 1000),
                usage=reply.usage,
                retry_after_seconds=reply.retry_after,
            )
            attempts.append(trace)
            if not simulated:
                try:
                    await asyncio.to_thread(ledger.finish, engine, trace)
                except SQLAlchemyError:
                    return result("degraded", "ledger_unavailable")
            if reply.choice:
                answer = reply.choice
                return result("fixture" if simulated else "live", "validated")
            if (
                reply.outcome not in {"unavailable", "rate_limited", "timeout"}
                or len(attempts) >= limit
            ):
                return result("degraded", reply.outcome)
            if reply.retry_after or reply.outcome != "unavailable":
                break
            # One transient retry, charged against both the route budget and database quotas.
            await asyncio.sleep(random.uniform(0.1, 0.3))
            reason = "retry"
    return result("degraded", attempts[-1].outcome if attempts else "no_eligible_provider")

"""Bounded routing. No path from the diary, free text or model output to execution."""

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
    AttemptTrace,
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
    data: RouteRequest | GatewayPreview, settings: Settings, engine: Engine | None
) -> RouteResult:
    simulated = isinstance(data, GatewayPreview)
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

    if data.case not in BRIEFS:
        return result("local", data.case.value)
    brief, answer = BRIEFS[data.case]
    if not simulated and not data.use_model:
        return result("local", "local_requested")
    deadline = monotonic() + DEADLINE
    limit = 2 if simulated else settings.llm_max_attempts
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
                        ledger.reserve, engine, option, attempt_id, reason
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
                    reply = await invoke(
                        provider, key, INSTRUCTIONS + brief, answer, transport=transport
                    )
            except TimeoutError:
                reply = Reply("timeout", Usage())
            trace = AttemptTrace(
                id=attempt_id,
                provider=provider,
                model=option.model,
                reason=reason,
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

from datetime import timedelta
from uuid import UUID

from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session

from app.models.gateway_model import Attempt
from app.schemas.gateway_schema import PROMPT_VERSION, SCHEMA_VERSION, AttemptTrace, ProviderStatus


def reserve(
    engine: Engine,
    route: ProviderStatus,
    attempt_id: UUID,
    reason: str,
    prompt_version: str = PROMPT_VERSION,
) -> str | None:
    """Keep the counter check and insert atomic across local processes."""
    with Session(engine) as session, session.begin():
        # Fixed application namespace, then one transaction-scoped lock per provider.
        key = {"gemini": 1, "groq": 2}[route.provider]
        session.execute(select(func.pg_advisory_xact_lock(184782, key)))
        now = session.scalar(select(func.clock_timestamp()))
        minute, day, cooldown = session.execute(
            select(
                func.count().filter(Attempt.reserved_at > now - timedelta(minutes=1)),
                func.count().filter(Attempt.reserved_at > now - timedelta(days=1)),
                func.max(Attempt.cooldown_until),
            ).where(Attempt.provider == route.provider)
        ).one()
        if cooldown and cooldown > now:
            return "cooldown"
        if day >= route.daily_limit or minute >= route.minute_limit:
            return "quota_exhausted"
        session.add(
            Attempt(
                id=attempt_id,
                provider=route.provider,
                model=route.model,
                reason=reason,
                prompt_version=prompt_version,
                schema_version=SCHEMA_VERSION,
            )
        )
    return None


def finish(engine: Engine, trace: AttemptTrace) -> None:
    delay = trace.retry_after_seconds
    with Session(engine) as session, session.begin():
        session.execute(
            update(Attempt)
            .where(Attempt.id == trace.id)
            .values(
                outcome=trace.outcome,
                elapsed_ms=trace.elapsed_ms,
                input_tokens=trace.usage.input_tokens,
                output_tokens=trace.usage.output_tokens,
                cooldown_until=func.clock_timestamp() + timedelta(seconds=delay) if delay else None,
            )
        )

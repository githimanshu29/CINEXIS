"""Resolve one public brief before building the graph. Keep the original mission spec immutable."""

import asyncio

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.config.database import Settings
from app.repositories import mission_repository as missions
from app.schemas.gateway_schema import RouteResult
from app.schemas.mission_schema import MissionCreate, MissionPreview
from app.services import gateway_service as gateway


def apply_choice(spec: MissionCreate | MissionPreview, choice: RouteResult):
    """Translate a validated pair to ordinary criteria. No dynamic tool names or arguments."""
    brief = gateway.DISCOVERY[spec.routing.brief]
    if choice.simulated or not any(
        (choice.tool, choice.evidence) == (allowed.tool, allowed.evidence)
        for allowed in (brief.default, brief.alternative)
    ):
        raise missions.Stopped("invalid_routing_decision")
    controls = {
        "thriller": {"intent": "investigation"},
        "sci_fi": {"intent": "specialists", "agents": ["sci_fi"], "sci_fi_focus": "speculation"},
        "hidden_gems": {"intent": "specialists", "agents": ["hidden_gems"]},
    }
    return type(spec).model_validate(spec.model_dump() | {"routing": None} | controls[choice.tool])


def resolve(session: Session, spec: MissionCreate, attempt: int, settings: Settings | None):
    request = spec.routing
    if request is None:
        return spec

    with session.begin():
        row = missions.get(session, spec.id, lock=True)
        missions.check(session, row, attempt)
        if "routing" in row.report:
            try:
                choice = RouteResult.model_validate(row.report["routing"])
            except ValidationError:
                raise missions.Stopped("invalid_routing_decision") from None
            return apply_choice(spec, choice)
        if row.report.get("routing_started"):
            # A previous worker may have sent the request. Do not spend a second slot.
            choice = gateway.local_choice(request, failure="routing_interrupted")
        elif not request.use_model:
            choice = gateway.local_choice(request)
        elif settings is None:
            choice = gateway.local_choice(request, failure="settings_unavailable")
        else:
            choice = None
            row.report = row.report | {"routing_started": True}

    if choice is None:
        # Both entry points are synchronous. No session transaction spans provider I/O.
        choice = asyncio.run(gateway.route(request, settings, session.get_bind()))

    resolved = apply_choice(spec, choice)
    with session.begin():
        row = missions.get(session, spec.id, lock=True)
        if row.status != "running" or row.attempts != attempt:
            raise missions.Stopped("inactive")
        row.report = {k: v for k, v in row.report.items() if k != "routing_started"} | {
            "routing": choice.model_dump(mode="json")
        }
    return resolved

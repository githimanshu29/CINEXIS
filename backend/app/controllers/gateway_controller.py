from fastapi import Request

from app.schemas.gateway_schema import GatewayPreview, ProviderStatus, RouteRequest, RouteResult
from app.services import gateway_service


def provider_status(request: Request) -> list[ProviderStatus]:
    """Configuration eligibility only. No provider request or quota reservation."""
    return gateway_service.status(request.app.state.settings, request.app.state.engine)


async def preview(data: GatewayPreview, request: Request) -> RouteResult:
    """Exercise a real SDK or HTTP adapter with synthetic responses and no network."""
    return await gateway_service.route(data, request.app.state.settings, None)


async def route(data: RouteRequest, request: Request) -> RouteResult:
    """Choose one suggested tool for a server-owned example. Does not execute a specialist."""
    return await gateway_service.route(data, request.app.state.settings, request.app.state.engine)

"""Network-free, synthetic HTTP responses for the same SDK paths used by the gateway."""

import httpx

from app.schemas.gateway_schema import Provider, Recommendation


def fixture_transport(provider: Provider, scenario: str, choice: Recommendation, attempt: int):
    def handle(request):
        if scenario == "rate_limit":
            return httpx.Response(
                429, headers={"Retry-After": "60"}, json={"error": {"message": "limit"}}
            )
        if scenario == "transient" and attempt == 1:
            return httpx.Response(503, json={"error": {"message": "temporary"}})
        text = choice.model_dump_json()
        if scenario == "invalid_json":
            text = "broken"
        if scenario == "unsupported":
            text = '{"tool":"thriller","evidence":"speculation"}'
        refused = scenario == "refusal"
        if provider == Provider.GEMINI:
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "finishReason": "SAFETY" if refused else "STOP",
                            "content": {"role": "model", "parts": [{"text": text}]},
                        }
                    ],
                    "usageMetadata": {"promptTokenCount": 32, "candidatesTokenCount": 12},
                },
            )
        return httpx.Response(
            200,
            json={
                "id": "fixture",
                "model": "fixture",
                "created": 1,
                "object": "chat.completion",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "content_filter" if refused else "stop",
                        "message": {"role": "assistant", "content": text},
                    }
                ],
                "usage": {"prompt_tokens": 32, "completion_tokens": 12, "total_tokens": 44},
            },
        )

    return httpx.MockTransport(handle)

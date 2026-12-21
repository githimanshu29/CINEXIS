"""Provider wire formats stop here. Callers receive no raw errors or headers."""

import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx
from google import genai
from google.genai import errors, types
from groq import APIConnectionError, APIStatusError, APITimeoutError, AsyncGroq
from pydantic import SecretStr

from app.schemas.gateway_schema import Provider, Recommendation, Usage

MODELS = {
    Provider.GEMINI: "gemini-3.1-flash-lite",
    Provider.GROQ: "openai/gpt-oss-20b",
    Provider.DEEPSEEK: "deepseek-flash",
}
SCHEMA = Recommendation.model_json_schema()
ENDPOINTS = {
    Provider.GEMINI: f"https://generativelanguage.googleapis.com/v1beta/models/{MODELS[Provider.GEMINI]}:generateContent",
    Provider.GROQ: "https://api.groq.com/openai/v1/chat/completions",
    Provider.DEEPSEEK: "https://api.deepseek.com/chat/completions",
}
MAX_TOKENS = 512
Allowed = Recommendation | tuple[Recommendation, ...]


@dataclass(frozen=True)
class Reply:
    outcome: str
    usage: Usage
    choice: Recommendation | None = None
    retry_after: int | None = None


def _retry_after(value: str | None) -> int | None:
    if not value:
        return None
    try:
        if value.isdecimal():
            return min(int(value), 315360000)
        when = parsedate_to_datetime(value)
        return max(0, math.ceil((when - datetime.now(UTC)).total_seconds()))
    except (TypeError, ValueError, OverflowError):
        return None


def _http_failure(code: int, response) -> Reply:
    wait = _retry_after(response.headers.get("retry-after")) if response is not None else None
    if code == 429:
        return Reply("rate_limited", Usage(), retry_after=wait or 60)
    if code in {408, 500, 502, 503, 504}:
        return Reply("unavailable", Usage(), retry_after=wait)
    return Reply("rejected", Usage())


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Repeated JSON key")
    return result


def _validate(content: str, usage: Usage, allowed: Allowed) -> Reply:
    if not isinstance(content, str) or len(content) > 1024:
        return Reply("invalid_response", usage)
    try:
        parsed = Recommendation.model_validate(json.loads(content, object_pairs_hook=_unique))
    except (ValueError, RecursionError):
        return Reply("invalid_response", usage)
    if parsed not in (allowed if isinstance(allowed, tuple) else (allowed,)):
        return Reply("invalid_response", usage)
    return Reply("success", usage, parsed)


async def _gemini(http, key, prompt, allowed):
    options = types.HttpOptions(
        base_url="https://generativelanguage.googleapis.com",
        httpx_async_client=http,
        retry_options=types.HttpRetryOptions(attempts=1),
        timeout=10000,
    )
    with genai.Client(api_key=key, vertexai=False, http_options=options) as client:
        async with client.aio as sdk:
            response = await sdk.models.generate_content(
                model=MODELS[Provider.GEMINI],
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_json_schema=SCHEMA,
                    max_output_tokens=MAX_TOKENS,
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                ),
            )
    meta = response.usage_metadata
    usage = (
        Usage(input_tokens=meta.prompt_token_count, output_tokens=meta.candidates_token_count)
        if meta
        else Usage()
    )
    if not response.candidates or response.candidates[0].finish_reason != "STOP":
        return Reply("refused", usage)
    parts = response.candidates[0].content.parts
    if len(parts) != 1 or not parts[0].text or parts[0].thought:
        return Reply("invalid_response", usage)
    return _validate(parts[0].text, usage, allowed)


async def _groq(http, key, prompt, allowed):
    async with AsyncGroq(
        api_key=key, base_url="https://api.groq.com", http_client=http, max_retries=0, timeout=10
    ) as client:
        result = await client.chat.completions.create(
            model=MODELS[Provider.GROQ],
            messages=[{"role": "user", "content": prompt}],
            max_completion_tokens=MAX_TOKENS,
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "route", "strict": True, "schema": SCHEMA},
            },
        )
    choice = result.choices[0]
    meta = result.usage
    usage = (
        Usage(input_tokens=meta.prompt_tokens, output_tokens=meta.completion_tokens)
        if meta
        else Usage()
    )
    if choice.finish_reason != "stop" or getattr(choice.message, "refusal", None):
        return Reply("refused", usage)
    return _validate(choice.message.content, usage, allowed)


async def _deepseek_fixture(http, prompt, allowed):
    response = await http.post(
        ENDPOINTS[Provider.DEEPSEEK],
        headers={"Authorization": "Bearer fixture"},
        json={
            "model": MODELS[Provider.DEEPSEEK],
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
            "thinking": {"type": "disabled"},
            "max_tokens": MAX_TOKENS,
        },
    )
    response.raise_for_status()
    result = response.json()
    choice = result["choices"][0]
    meta = result.get("usage") or {}
    usage = Usage(
        input_tokens=meta.get("prompt_tokens"), output_tokens=meta.get("completion_tokens")
    )
    if choice["finish_reason"] != "stop" or choice["message"].get("refusal"):
        return Reply("refused", usage)
    return _validate(choice["message"]["content"], usage, allowed)


async def invoke(
    provider: Provider,
    key: SecretStr,
    prompt: str,
    allowed: Allowed,
    *,
    transport: httpx.MockTransport | None = None,
) -> Reply:
    """One reservation permits at most one outbound HTTP request."""
    sent = False

    async def check_request(request):
        nonlocal sent
        if request.method != "POST" or str(request.url) != ENDPOINTS[provider]:
            raise ValueError("Unexpected SDK destination")
        if sent:
            raise ValueError("Second SDK request blocked")
        sent = True

    try:
        async with httpx.AsyncClient(
            transport=transport,
            follow_redirects=False,
            timeout=10,
            trust_env=False,
            event_hooks={"request": [check_request]},
        ) as http:
            if provider == Provider.GEMINI:
                return await _gemini(http, key.get_secret_value(), prompt, allowed)
            if provider == Provider.GROQ:
                return await _groq(http, key.get_secret_value(), prompt, allowed)
            if isinstance(transport, httpx.MockTransport):
                return await _deepseek_fixture(http, prompt, allowed)
            return Reply("rejected", Usage())
    except errors.APIError as exc:
        return _http_failure(exc.code, exc.response)
    except APIStatusError as exc:
        return _http_failure(exc.status_code, exc.response)
    except httpx.HTTPStatusError as exc:
        return _http_failure(exc.response.status_code, exc.response)
    except (APITimeoutError, httpx.TimeoutException, TimeoutError):
        return Reply("timeout", Usage())
    except (APIConnectionError, httpx.NetworkError):
        return Reply("unavailable", Usage())
    except Exception:
        # Unrecognized SDK and parse failures must never expose raw messages or trigger retries.
        return Reply("invalid_response", Usage())

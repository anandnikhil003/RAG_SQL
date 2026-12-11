"""
llm/client.py  -  sends a chat request to an Azure OpenAI deployment and returns the reply.

How an Azure OpenAI "chat completions" call works (plain HTTP):
  POST <full deployment URL>
  headers: api-key: <secret key>, Content-Type: application/json
  body:    {"messages": [{"role": "system", "content": "..."}, {"role": "user", "content": "..."}], ...}
  reply:   {"choices": [{"message": {"role": "assistant", "content": "..."}}], "usage": {...}}

The model name (gpt-4o) is NOT in the body: it is part of the URL (".../deployments/gpt-4o/...").
"""

# "time" measures how long each call takes (latency).
import time

# "httpx" sends HTTP requests (like a browser does, but from Python).
import httpx

from backend.llm.providers import LLMProvider, get_providers

# Seconds to wait for a reply before giving up on a provider.
# Generous because a reasoning model (gpt-5.1) may think for a while before writing SQL.
TIMEOUT_SECONDS = 60

# HTTP status codes where trying the OTHER provider makes sense:
#   400 this model rejected a field (e.g. "unsupported_parameter"), another model may accept it
#   401/403 wrong key or no access, 404 wrong URL/deployment -> this provider is misconfigured
#   408 timeout, 429 rate limit / quota, 5xx Azure-side problems -> this provider is unavailable
FALLBACK_STATUS_CODES = {400, 401, 403, 404, 408, 429, 500, 502, 503, 504}

# Exception: a 400 caused by Azure's CONTENT FILTER (the prompt or answer was judged harmful).
# Both deployments use the same safety filtering, so retrying elsewhere won't help. Report it.
NO_FALLBACK_ERROR_CODES = {"content_filter"}


def adapt_options(provider: LLMProvider, options: dict) -> dict:
    """Translate generic options into the field names THIS provider's model accepts.

    The rest of our code always writes max_tokens=... and temperature=...; this function
    renames or removes them, so callers never need to know which model is behind the URL.
    """
    adapted = dict(options)                         # copy: never change the caller's dictionary

    # Rename "max_tokens" -> "max_completion_tokens" for reasoning models.
    if "max_tokens" in adapted and provider.token_param != "max_tokens":
        adapted[provider.token_param] = adapted.pop("max_tokens")

    # Reasoning models only allow their default temperature, so leave the field out entirely.
    if not provider.supports_temperature:
        adapted.pop("temperature", None)

    return adapted


def error_code(response: httpx.Response) -> str | None:
    """Read Azure's error code (e.g. "content_filter") from an error reply, if present."""
    try:
        return response.json().get("error", {}).get("code")
    except ValueError:                              # body was not JSON
        return None


class LLMError(Exception):
    """Raised when an LLM call fails. `can_fallback` says whether trying another provider is sensible."""

    def __init__(self, provider: str, message: str, can_fallback: bool, code: str | None = None):
        super().__init__(f"[{provider}] {message}")
        self.provider = provider
        self.can_fallback = can_fallback
        self.code = code            # Azure's error code if any, e.g. "content_filter"


def call_provider(provider: LLMProvider, messages: list[dict], **options) -> dict:
    """Send ONE request to ONE provider. Returns the parsed JSON reply.

    `**options` = any extra body fields, e.g. max_tokens=200, temperature=0, tools=[...].
    """
    body = {"messages": messages, **adapt_options(provider, options)}
    headers = {
        "api-key": provider.api_key,           # Azure's authentication header
        "Content-Type": "application/json",
    }

    start = time.perf_counter()                # start the stopwatch
    try:
        response = httpx.post(provider.url, headers=headers, json=body, timeout=TIMEOUT_SECONDS)
    except httpx.HTTPError as error:
        # Network problems: no internet, DNS, proxy, TLS certificate, timeout...
        raise LLMError(provider.name, f"network error: {type(error).__name__}: {error}", can_fallback=True)
    latency_ms = round((time.perf_counter() - start) * 1000)

    if response.status_code != 200:
        code = error_code(response)
        # Azure puts a JSON error explanation in the body. Show only the first 300 characters.
        raise LLMError(
            provider.name,
            f"HTTP {response.status_code} ({code}): {response.text[:300]}",
            can_fallback=(
                response.status_code in FALLBACK_STATUS_CODES
                and code not in NO_FALLBACK_ERROR_CODES
            ),
            code=code,
        )

    try:
        data = response.json()                 # JSON text -> Python dictionary
    except ValueError:
        raise LLMError(provider.name, "reply was not valid JSON", can_fallback=True)

    # Add our own bookkeeping fields (underscore = "ours, not Azure's").
    data["_provider"] = provider.name
    data["_latency_ms"] = latency_ms
    return data


def chat_completion(messages: list[dict], **options) -> dict:
    """Send a request using the first provider that works (automatic fallback)."""
    providers, missing = get_providers()
    if not providers:
        raise LLMError("config", f"no LLM provider configured; missing in .env: {', '.join(missing)}", can_fallback=False)

    errors = []
    for provider in providers:                 # try them in order: primary first, then backup
        try:
            return call_provider(provider, messages, **options)
        except LLMError as error:
            print(f"LLM call failed: {error}")  # visible in the backend terminal
            errors.append(str(error))
            if not error.can_fallback:
                raise                          # e.g. a 400: retrying elsewhere won't help

    # Every provider failed.
    raise LLMError("all", " | ".join(errors), can_fallback=False)


def extract_text(reply: dict) -> str:
    """Pull the assistant's text out of a chat-completions reply."""
    # reply["choices"] is a list (usually 1 item); each has a "message" with "content".
    return reply["choices"][0]["message"].get("content") or ""

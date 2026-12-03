"""Synchronous, provider-neutral LLM client with bounded transient retries."""

from __future__ import annotations

import logging
import time
from typing import Any, Sequence

import httpx

from ai_team.config import Settings

logger = logging.getLogger(__name__)


class LLMError(Exception):
    """LLM provider or response failure."""


class LLMTimeoutError(LLMError):
    """The LLM request timed out after retrying."""


class LLMRateLimitError(LLMError):
    """The provider rate-limited all request attempts."""


class LLMClient:
    """Call OpenAI-compatible, Anthropic Messages, or deterministic stub APIs."""

    def __init__(self, settings: Settings | None = None) -> None:
        """Initialize from explicit settings or the process environment."""
        self.settings = settings or Settings.from_env()

    def complete(
        self,
        messages: Sequence[dict[str, str]],
        temperature: float = 0.0,
        max_tokens: int | None = None,
        timeout: float = 60.0,
    ) -> str:
        """Generate a completion, retrying transient failures up to three times."""
        provider = self.settings.llm_provider.lower()
        if provider == "stub":
            return "Stub response"
        if provider not in {"openai", "anthropic"}:
            raise LLMError(f"Unsupported LLM provider: {provider}")
        if not self.settings.llm_api_key:
            raise LLMError(f"LLM_API_KEY is required for provider {provider}")
        request_timeout = httpx.Timeout(timeout)
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                return self._request(provider, messages, temperature, max_tokens, request_timeout)
            except httpx.TimeoutException as exc:
                last_error = exc
                if attempt == 2:
                    raise LLMTimeoutError("LLM request timed out after 3 attempts") from exc
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if status == 429:
                    last_error = exc
                    if attempt == 2:
                        raise LLMRateLimitError("LLM provider rate limit persisted after 3 attempts") from exc
                elif status >= 500:
                    last_error = exc
                    if attempt == 2:
                        raise LLMError(f"LLM provider returned HTTP {status}") from exc
                else:
                    raise LLMError(f"LLM provider returned HTTP {status}") from exc
            except httpx.HTTPError as exc:
                raise LLMError("LLM request failed") from exc
            if attempt < 2:
                delay = 0.25 * (2**attempt)
                logger.warning("Transient %s error from %s; retrying in %.2fs", type(last_error).__name__, provider, delay)
                time.sleep(delay)
        raise LLMError("LLM request failed") from last_error

    def _request(
        self,
        provider: str,
        messages: Sequence[dict[str, str]],
        temperature: float,
        max_tokens: int | None,
        timeout: httpx.Timeout,
    ) -> str:
        """Perform one provider HTTP request and decode its text response."""
        if provider == "openai":
            base = (self.settings.llm_base_url or "https://api.openai.com/v1").rstrip("/")
            body: dict[str, Any] = {"model": self.settings.llm_model or "gpt-4o-mini", "messages": list(messages), "temperature": temperature}
            if max_tokens is not None:
                body["max_tokens"] = max_tokens
            response = httpx.post(f"{base}/chat/completions", headers={"Authorization": f"Bearer {self.settings.llm_api_key}"}, json=body, timeout=timeout)
            _raise_for_status(response)
            try:
                result = response.json()["choices"][0]["message"]["content"]
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise LLMError("OpenAI-compatible API returned an invalid response") from exc
            if not isinstance(result, str):
                raise LLMError("OpenAI-compatible API returned non-text content")
            return result

        base = (self.settings.llm_base_url or "https://api.anthropic.com/v1").rstrip("/")
        system_parts = [item["content"] for item in messages if item.get("role") == "system"]
        chat_messages = [{"role": item.get("role", "user"), "content": item.get("content", "")} for item in messages if item.get("role") != "system"]
        body = {"model": self.settings.llm_model or "claude-3-5-haiku-latest", "messages": chat_messages, "temperature": temperature, "max_tokens": max_tokens or 1024}
        if system_parts:
            body["system"] = "\n\n".join(system_parts)
        response = httpx.post(
            f"{base}/messages",
            headers={"x-api-key": str(self.settings.llm_api_key), "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json=body,
            timeout=timeout,
        )
        _raise_for_status(response)
        try:
            content = response.json()["content"]
            result = "".join(block["text"] for block in content if block.get("type") == "text")
        except (ValueError, KeyError, TypeError) as exc:
            raise LLMError("Anthropic API returned an invalid response") from exc
        if not result:
            raise LLMError("Anthropic API returned an empty response")
        return result


def _raise_for_status(response: httpx.Response) -> None:
    """Raise a consistently typed status error, including for mocked responses."""
    if response.status_code >= 400:
        request = response.request if response.request is not None else httpx.Request("POST", "https://llm.invalid")
        raise httpx.HTTPStatusError(
            f"HTTP {response.status_code}", request=request, response=response
        )

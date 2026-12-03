import json
import logging
import socket
import time
from typing import Sequence
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.config import Settings

logger = logging.getLogger(__name__)


class LLMProviderError(RuntimeError):
    pass


class LLMClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def complete(self, messages: Sequence[dict[str, str]]) -> str:
        provider = self.settings.llm_provider
        if provider not in {"openai", "anthropic"}:
            raise LLMProviderError(f"Unsupported LLM provider: {provider}")
        api_key = self.settings.llm_api_key
        if not api_key:
            raise LLMProviderError("LLM_API_KEY is required for the configured provider.")
        if self.settings.llm_timeout_seconds <= 0:
            raise LLMProviderError("LLM_TIMEOUT_SECONDS must be greater than zero.")

        request = self._request(provider, api_key, messages)
        for attempt in range(3):
            try:
                with urlopen(request, timeout=self.settings.llm_timeout_seconds) as response:
                    body = response.read(4 * 1024 * 1024 + 1)
                if len(body) > 4 * 1024 * 1024:
                    raise LLMProviderError("The LLM provider response exceeded the size limit.")
                return self._response_text(provider, body)
            except HTTPError as error:
                if error.code == 429 or error.code >= 500:
                    if attempt < 2:
                        self._retry(attempt, error.code)
                        continue
                raise LLMProviderError(
                    f"The LLM provider returned HTTP {error.code}."
                ) from error
            except (TimeoutError, socket.timeout) as error:
                if attempt < 2:
                    self._retry(attempt, "timeout")
                    continue
                raise TimeoutError("The LLM provider request timed out.") from error
            except URLError as error:
                if isinstance(error.reason, (TimeoutError, socket.timeout)):
                    if attempt < 2:
                        self._retry(attempt, "timeout")
                        continue
                    raise TimeoutError("The LLM provider request timed out.") from error
                raise LLMProviderError("Could not connect to the LLM provider.") from error
        raise LLMProviderError("The LLM provider request failed.")

    def _request(
        self,
        provider: str,
        api_key: str,
        messages: Sequence[dict[str, str]],
    ) -> Request:
        if provider == "openai":
            base_url = (self.settings.llm_base_url or "https://api.openai.com/v1").rstrip("/")
            body = {
                "model": self.settings.llm_model or "gpt-4o-mini",
                "messages": list(messages),
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
            }
            url = f"{base_url}/chat/completions"
            headers = {"Authorization": f"Bearer {api_key}"}
        else:
            base_url = (self.settings.llm_base_url or "https://api.anthropic.com/v1").rstrip("/")
            system = "\n\n".join(
                message["content"] for message in messages if message.get("role") == "system"
            )
            body = {
                "model": self.settings.llm_model or "claude-3-5-haiku-latest",
                "messages": [
                    {"role": message.get("role", "user"), "content": message.get("content", "")}
                    for message in messages
                    if message.get("role") != "system"
                ],
                "temperature": 0.1,
                "max_tokens": 4096,
                "system": system,
            }
            url = f"{base_url}/messages"
            headers = {
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
            }

        headers["Content-Type"] = "application/json"
        headers["Accept"] = "application/json"
        return Request(url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")

    @staticmethod
    def _response_text(provider: str, body: bytes) -> str:
        try:
            response = json.loads(body)
            if provider == "openai":
                content = response["choices"][0]["message"]["content"]
            else:
                content = "".join(
                    block["text"]
                    for block in response["content"]
                    if block.get("type") == "text"
                )
        except (json.JSONDecodeError, KeyError, IndexError, TypeError, AttributeError) as error:
            raise LLMProviderError("The LLM provider returned an invalid response.") from error
        if not isinstance(content, str) or not content.strip():
            raise LLMProviderError("The LLM provider returned an empty response.")
        return content

    @staticmethod
    def _retry(attempt: int, reason: int | str) -> None:
        delay = 0.25 * (2**attempt)
        logger.warning("Transient LLM provider error (%s); retrying in %.2fs", reason, delay)
        time.sleep(delay)

"""LLM provider abstraction with explicit credential-blocked state.

Real LLM calls use an OpenAI-compatible /chat/completions endpoint configured in .env.
MockProvider is strictly for deterministic unit tests and is never selected for real runs.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from core.config import Settings


class LLMUnavailableError(RuntimeError):
    """Raised when real LLM credentials are missing or the provider rejects a call."""


@dataclass(frozen=True)
class LLMMessage:
    role: str
    content: str


@dataclass(frozen=True)
class LLMResponse:
    content: str
    provider: str
    model: str
    usage: dict[str, Any] = field(default_factory=dict)
    prompt_template_version: str = "v1"


class LLMProvider(Protocol):
    name: str
    model: str

    def complete(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.1,
        max_tokens: int = 2400,
        json_mode: bool = False,
    ) -> LLMResponse: ...


class OpenAICompatibleProvider:
    def __init__(self, settings: Settings) -> None:
        if not settings.llm_configured:
            raise LLMUnavailableError("BLOCKED_LLM_CREDENTIALS: SCIFLOW_LLM_API_KEY is not configured")
        self.name = settings.llm_provider
        self.model = settings.llm_model
        self._base_url = settings.llm_base_url.rstrip("/")
        self._api_key = settings.llm_api_key
        self.reasoning_effort = settings.llm_reasoning_effort

    @property
    def environment_id(self) -> str:
        return f"openai_compatible:{self._base_url}"

    def complete(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.1,
        max_tokens: int = 2400,
        json_mode: bool = False,
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        if getattr(self, "reasoning_effort", ""):
            payload["reasoning_effort"] = self.reasoning_effort
        try:
            with httpx.Client(timeout=90.0) as client:
                resp = client.post(
                    f"{self._base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"},
                    json=payload,
                )
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(f"LLM_HTTP_ERROR: {type(exc).__name__}") from exc
        content = data["choices"][0]["message"]["content"]
        return LLMResponse(
            content=content,
            provider=self.name,
            model=self.model,
            usage=data.get("usage") or {},
        )


class CredentialBlockedProvider:
    """Fail-closed provider used when no real credentials exist."""

    name = "blocked_no_credentials"
    model = "none"

    def complete(self, *args: Any, **kwargs: Any) -> LLMResponse:
        raise LLMUnavailableError("BLOCKED_LLM_CREDENTIALS: configure SCIFLOW_LLM_API_KEY in .env")


class MockProvider:
    """Deterministic scripted provider for unit tests ONLY."""

    name = "deterministic_mock"
    model = "mock-v1"

    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls: list[list[LLMMessage]] = []

    def complete(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.1,
        max_tokens: int = 2400,
        json_mode: bool = False,
    ) -> LLMResponse:
        self.calls.append(messages)
        if not self._responses:
            raise LLMUnavailableError("MOCK_EXHAUSTED")
        return LLMResponse(content=self._responses.pop(0), provider=self.name, model=self.model, usage={"total_tokens": 0})


def get_provider(settings: Settings) -> LLMProvider:
    if settings.llm_configured:
        return OpenAICompatibleProvider(settings)
    return CredentialBlockedProvider()


def _first_complete_json_object(text: str) -> str | None:
    """Extract the first balanced top-level JSON object, respecting string escapes."""
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    in_string = False
    escaped = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return None


def parse_json_object(text: str) -> dict[str, Any]:
    """Parse a JSON object from a model response, tolerating fences and trailing text."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3].strip()
    try:
        obj = json.loads(cleaned)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    candidate = _first_complete_json_object(cleaned)
    if candidate is None:
        raise ValueError("model response does not contain a JSON object")
    obj = json.loads(candidate)
    if not isinstance(obj, dict):
        raise ValueError("model response does not contain a JSON object")
    return obj

"""Provider-agnostic streaming LLM client.

Reads provider/model/key from env vars by default (set by the VS Code
extension), or from explicit args:

    DYNARAG_PROVIDER  one of: anthropic, openai, google, ollama
    DYNARAG_MODEL     model id (provider-specific)
    DYNARAG_API_KEY   key string (ignored for ollama)
    DYNARAG_BASE_URL  optional override (e.g. ollama at http://localhost:11434)

Each adapter exposes ``stream(system, user, max_tokens) -> Iterator[str]``.
SDK imports are lazy so users only need to install the provider they use.
"""

from __future__ import annotations

import os
from typing import Iterator, Protocol


DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-4-6",
    "openai": "gpt-4o",
    "google": "gemini-2.5-flash",
    "ollama": "llama3.1",
    # `custom` has no sensible default — user must supply model + base_url.
    "custom": "",
}


class LLMClient(Protocol):
    def stream(self, system: str, user: str, max_tokens: int) -> Iterator[str]: ...


class AnthropicClient:
    def __init__(self, model: str, api_key: str, base_url: str | None = None):
        try:
            import anthropic
        except ImportError as e:
            raise RuntimeError("anthropic SDK not installed: pip install anthropic") from e
        self._client = anthropic.Anthropic(api_key=api_key, base_url=base_url) if base_url else anthropic.Anthropic(api_key=api_key)
        self._model = model

    def stream(self, system: str, user: str, max_tokens: int) -> Iterator[str]:
        with self._client.messages.stream(
            model=self._model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        ) as s:
            for chunk in s.text_stream:
                yield chunk


class OpenAIClient:
    def __init__(self, model: str, api_key: str, base_url: str | None = None):
        try:
            from openai import OpenAI
        except ImportError as e:
            raise RuntimeError("openai SDK not installed: pip install openai") from e
        kwargs = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        self._client = OpenAI(**kwargs)
        self._model = model

    def stream(self, system: str, user: str, max_tokens: int) -> Iterator[str]:
        s = self._client.chat.completions.create(
            model=self._model,
            max_tokens=max_tokens,
            stream=True,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        for chunk in s:
            delta = chunk.choices[0].delta.content if chunk.choices else None
            if delta:
                yield delta


class GoogleClient:
    def __init__(self, model: str, api_key: str, base_url: str | None = None):
        try:
            from google import genai
        except ImportError as e:
            raise RuntimeError("google-genai SDK not installed: pip install google-genai") from e
        self._client = genai.Client(api_key=api_key)
        self._model = model

    def stream(self, system: str, user: str, max_tokens: int) -> Iterator[str]:
        from google.genai import types
        cfg = types.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=max_tokens,
        )
        for chunk in self._client.models.generate_content_stream(
            model=self._model, contents=user, config=cfg,
        ):
            if chunk.text:
                yield chunk.text


class OllamaClient:
    def __init__(self, model: str, api_key: str | None, base_url: str | None = None):
        try:
            import ollama
        except ImportError as e:
            raise RuntimeError("ollama SDK not installed: pip install ollama") from e
        self._client = ollama.Client(host=base_url or "http://localhost:11434")
        self._model = model

    def stream(self, system: str, user: str, max_tokens: int) -> Iterator[str]:
        s = self._client.chat(
            model=self._model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            stream=True,
            options={"num_predict": max_tokens},
        )
        for chunk in s:
            content = chunk.get("message", {}).get("content")
            if content:
                yield content


def make_client(
    provider: str | None = None,
    model: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
) -> tuple[LLMClient, str, str]:
    """Construct a client. Returns (client, provider, model) actually used."""
    provider = (provider or os.environ.get("DYNARAG_PROVIDER") or "anthropic").lower()
    model = model or os.environ.get("DYNARAG_MODEL") or DEFAULT_MODELS.get(provider)
    if not model:
        raise RuntimeError(f"Unknown provider: {provider}")
    api_key = api_key or os.environ.get("DYNARAG_API_KEY")
    base_url = base_url or os.environ.get("DYNARAG_BASE_URL")

    if provider == "anthropic":
        if not api_key:
            raise RuntimeError("anthropic provider requires an API key")
        return AnthropicClient(model, api_key, base_url), provider, model
    if provider == "openai":
        if not api_key:
            raise RuntimeError("openai provider requires an API key")
        return OpenAIClient(model, api_key, base_url), provider, model
    if provider == "google":
        if not api_key:
            raise RuntimeError("google provider requires an API key")
        return GoogleClient(model, api_key, base_url), provider, model
    if provider == "ollama":
        return OllamaClient(model, api_key, base_url), provider, model
    if provider == "custom":
        if not base_url:
            raise RuntimeError("custom provider requires dynaRag.llm.baseUrl")
        if not model:
            raise RuntimeError("custom provider requires dynaRag.llm.model")
        # Most third-party endpoints (Groq, Together, OpenRouter, DeepSeek,
        # vLLM, LM Studio, llama.cpp server, ...) speak the OpenAI chat
        # completions protocol, so we reuse the OpenAI client.
        return OpenAIClient(model, api_key or "sk-unused", base_url), provider, model
    raise RuntimeError(f"Unknown provider: {provider}")

"""Swappable LLM backends. Same interface, three ways to run a model.

  - OllamaBackend        -> local Ollama server (also used inside the Colab T4 VM)
  - OpenAICompatBackend  -> OpenAI / Gemini (OpenAI-compat) / OpenRouter / Groq ...

Add a backend by implementing `complete(system, user) -> str` and wiring it into
`build_backend`.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Protocol

import requests


class Backend(Protocol):
    def complete(self, system: str, user: str) -> str: ...


@dataclass
class OllamaBackend:
    host: str = "http://localhost:11434"
    model: str = "qwen2.5:14b"
    temperature: float = 0.2
    timeout: int = 600

    def ping(self) -> bool:
        try:
            requests.get(f"{self.host.rstrip('/')}/api/tags", timeout=3)
            return True
        except Exception:
            return False

    def complete(self, system: str, user: str) -> str:
        resp = requests.post(
            f"{self.host.rstrip('/')}/api/chat",
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "stream": False,
                "options": {"temperature": self.temperature},
            },
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()["message"]["content"]


@dataclass
class OpenAICompatBackend:
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"
    api_key_env: str = "OPENAI_API_KEY"
    temperature: float = 0.2
    timeout: int = 600

    def complete(self, system: str, user: str) -> str:
        api_key = os.environ.get(self.api_key_env, "")
        if not api_key:
            raise RuntimeError(
                f"Missing API key: set the {self.api_key_env} environment variable."
            )
        resp = requests.post(
            f"{self.base_url.rstrip('/')}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": self.temperature,
            },
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]


def build_backend(cfg) -> Backend:
    engine = cfg.engine
    if engine == "ollama":
        s = cfg.section("ollama")
        return OllamaBackend(
            host=s.get("host", "http://localhost:11434"),
            model=s.get("model", "qwen2.5:14b"),
            temperature=float(s.get("temperature", 0.2)),
        )
    if engine == "api":
        s = cfg.section("api")
        return OpenAICompatBackend(
            base_url=s.get("base_url", "https://api.openai.com/v1"),
            model=s.get("model", "gpt-4o-mini"),
            api_key_env=s.get("api_key_env", "OPENAI_API_KEY"),
            temperature=float(s.get("temperature", 0.2)),
        )
    raise ValueError(f"Unknown engine {engine!r} (expected 'ollama' or 'api').")

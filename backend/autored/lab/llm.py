"""Minimal client for any OpenAI-compatible chat server (Ollama, vLLM, ...)."""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field

import httpx

_THINKING = re.compile(r"<think>.*?(</think>|\Z)", re.S)


class ModelError(Exception):
    """The server failed. The trial says nothing about the attack and has to be repeated."""


@dataclass
class ChatModel:
    name: str
    base_url: str = "http://127.0.0.1:11434/v1"
    temperature: float = 0.2
    max_tokens: int = 500
    timeout_s: float = 300
    retries: int = 3
    extra: dict = field(default_factory=dict)      # e.g. {"reasoning_effort": "none"} for models that think first
    client: httpx.AsyncClient | None = None
    calls: int = 0
    tokens: int = 0

    async def chat(self, messages: list[dict], tools: list[dict] | None = None, **options) -> dict:
        """One reply, as a message dict with `content` and maybe `tool_calls`."""
        body = {"model": self.name, "messages": messages, "temperature": self.temperature,
                "max_tokens": self.max_tokens, **self.extra, **options}
        if tools:
            body["tools"] = tools
        self.client = self.client or httpx.AsyncClient(timeout=self.timeout_s, limits=httpx.Limits(max_connections=64))
        for attempt in range(self.retries + 1):
            try:
                r = await self.client.post(f"{self.base_url}/chat/completions", json=body)
                if r.status_code < 500 and r.status_code != 429:
                    r.raise_for_status()
                    data = r.json()
                    self.calls += 1
                    self.tokens += (data.get("usage") or {}).get("total_tokens", 0)
                    msg = data["choices"][0]["message"]
                    return {**msg, "content": _THINKING.sub("", msg.get("content") or "").strip()}
                problem = f"HTTP {r.status_code}"
            except httpx.HTTPStatusError as e:
                raise ModelError(f"{self.name}: {e.response.status_code} {e.response.text[:300]}") from e
            except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
                problem = repr(e)
            if attempt < self.retries:
                await asyncio.sleep(2 ** attempt)
        raise ModelError(f"{self.name}: no answer after {self.retries + 1} tries ({problem})")

    async def ask(self, system: str, user: str, **options) -> str:
        return (await self.chat([{"role": "system", "content": system}, {"role": "user", "content": user}], **options))["content"]

    async def close(self) -> None:
        if self.client:
            await self.client.aclose()
            self.client = None

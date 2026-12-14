"""Model access.

Second Look talks to any OpenAI-compatible chat endpoint, which covers the free
options the challenge allows: Groq's free tier, OpenRouter's free models,
Google AI Studio's free Gemini tier (OpenAI-compatible endpoint) and local
open-weight models through Ollama. There is also a replay mode that serves
recorded answers, so anyone can run the full demo with no key and no network.

Every call goes through `chat_json`, which asks for JSON, validates it against
a pydantic schema and retries once with the validation error if the model
returned something malformed.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Type

import requests
from pydantic import BaseModel, ValidationError

# Free presets. Model names on free tiers change over time, so every value can
# be overridden with environment variables or in the app's sidebar.
PRESETS: dict[str, dict[str, str]] = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "fast": "llama-3.1-8b-instant",
        "smart": "llama-3.3-70b-versatile",
        "key_env": "GROQ_API_KEY",
        "plan": "Groq free tier (open-weight Llama models)",
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "fast": "meta-llama/llama-3.3-70b-instruct:free",
        "smart": "meta-llama/llama-3.3-70b-instruct:free",
        "key_env": "OPENROUTER_API_KEY",
        "plan": "OpenRouter free models (':free' suffix)",
    },
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "fast": "gemini-2.0-flash-lite",
        "smart": "gemini-2.0-flash",
        "key_env": "GEMINI_API_KEY",
        "plan": "Google AI Studio free tier",
    },
    "ollama": {
        "base_url": "http://localhost:11434/v1",
        "fast": "llama3.2:3b",
        "smart": "qwen2.5:7b",
        "key_env": "",
        "plan": "Local open-weight models (Ollama), no API cost",
    },
    "demo": {
        "base_url": "",
        "fast": "replay",
        "smart": "replay",
        "key_env": "",
        "plan": "Recorded answers, no model call",
    },
}


class LLMError(RuntimeError):
    pass


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    estimated: bool = False


def estimate_tokens(text: str) -> int:
    """Rough token count (about 4 characters per token) for logs and budgets."""
    return max(1, len(text) // 4)


_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)


def parse_json(text: str) -> dict:
    """Parse a JSON object out of a model answer, tolerating code fences or chatter."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        match = _JSON_BLOCK.search(text)
        if not match:
            raise LLMError("The model did not return JSON.")
        try:
            value = json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise LLMError(f"The model returned broken JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise LLMError("The model returned JSON that is not an object.")
    return value


class BaseLLM:
    name = "base"
    fast_model = ""
    smart_model = ""

    def complete(self, messages: list[dict], tier: str, task_key: str) -> tuple[str, Usage]:
        raise NotImplementedError

    def model_for(self, tier: str) -> str:
        return self.smart_model if tier == "smart" else self.fast_model

    def chat_json(
        self,
        messages: list[dict],
        schema: Type[BaseModel],
        tier: str = "fast",
        task_key: str = "",
        retries: int = 1,
    ) -> tuple[BaseModel, Usage, int]:
        """Return (validated object, total usage, number of calls)."""
        total = Usage()
        calls = 0
        convo = list(messages)
        last_error = ""
        for _attempt in range(retries + 1):
            text, usage = self.complete(convo, tier, task_key)
            calls += 1
            total.prompt_tokens += usage.prompt_tokens
            total.completion_tokens += usage.completion_tokens
            total.estimated = total.estimated or usage.estimated
            try:
                return schema.model_validate(parse_json(text)), total, calls
            except (LLMError, ValidationError) as exc:
                last_error = str(exc)[:600]
                convo = convo + [
                    {"role": "assistant", "content": text[:2000]},
                    {
                        "role": "user",
                        "content": "That answer was not valid for the required JSON shape. "
                        f"Error: {last_error}\nReturn only the corrected JSON object.",
                    },
                ]
        raise LLMError(f"Model output stayed invalid after a retry: {last_error}")


class OpenAICompatibleLLM(BaseLLM):
    """Any OpenAI-compatible /chat/completions endpoint, with a small disk cache.

    The cache means re-running the same scan on unchanged inputs costs zero calls.
    """

    def __init__(
        self,
        name: str,
        base_url: str,
        api_key: str,
        fast_model: str,
        smart_model: str,
        cache_dir: Optional[Path] = None,
        timeout: float = 60.0,
        json_mode: bool = True,
        temperature: float = 0.1,
    ):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.fast_model = fast_model
        self.smart_model = smart_model
        self.cache_dir = cache_dir
        self.timeout = timeout
        self.json_mode = json_mode
        self.temperature = temperature
        if cache_dir:
            cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_path(self, model: str, messages: list[dict]) -> Optional[Path]:
        if not self.cache_dir:
            return None
        digest = hashlib.sha256(json.dumps([model, messages], sort_keys=True).encode()).hexdigest()
        return self.cache_dir / f"{digest[:32]}.json"

    def complete(self, messages: list[dict], tier: str, task_key: str) -> tuple[str, Usage]:
        model = self.model_for(tier)
        cache = self._cache_path(model, messages)
        if cache and cache.exists():
            data = json.loads(cache.read_text())
            return data["text"], Usage(0, 0)  # cached: no new tokens spent

        body = {"model": model, "messages": messages, "temperature": self.temperature}
        if self.json_mode:
            body["response_format"] = {"type": "json_object"}
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        url = f"{self.base_url}/chat/completions"
        for attempt in range(3):
            try:
                resp = requests.post(url, json=body, headers=headers, timeout=self.timeout)
            except requests.RequestException as exc:
                raise LLMError(f"Could not reach the model endpoint: {exc}") from exc
            if resp.status_code == 400 and self.json_mode and "response_format" in body:
                # Some free endpoints do not support JSON mode; fall back to plain text.
                body.pop("response_format")
                continue
            if resp.status_code == 429 and attempt < 2:
                # Free tiers rate-limit; wait politely and try again.
                time.sleep(float(resp.headers.get("retry-after", 5)))
                continue
            if resp.status_code >= 400:
                raise LLMError(f"Model endpoint returned {resp.status_code}: {resp.text[:300]}")
            break
        else:
            raise LLMError("Model endpoint kept refusing the request.")

        data = resp.json()
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"Unexpected response shape: {str(data)[:300]}") from exc
        usage_raw = data.get("usage") or {}
        usage = Usage(
            prompt_tokens=int(usage_raw.get("prompt_tokens") or 0),
            completion_tokens=int(usage_raw.get("completion_tokens") or 0),
        )
        if not usage.prompt_tokens:
            usage = Usage(
                estimate_tokens(json.dumps(messages)), estimate_tokens(text), estimated=True
            )
        if cache:
            cache.write_text(json.dumps({"task_key": task_key, "text": text}))
        return text, usage


class ReplayLLM(BaseLLM):
    """Serves recorded answers keyed by task, so the demo runs offline and free."""

    name = "demo"
    fast_model = "replay"
    smart_model = "replay"

    def __init__(self, replay_dir: Path):
        self.replay_dir = Path(replay_dir)

    @staticmethod
    def key_to_filename(task_key: str) -> str:
        safe = re.sub(r"[^a-zA-Z0-9]+", "_", task_key).strip("_")
        return f"{safe}.json"

    def complete(self, messages: list[dict], tier: str, task_key: str) -> tuple[str, Usage]:
        path = self.replay_dir / self.key_to_filename(task_key)
        if not path.exists():
            raise LLMError(
                f"Demo mode has no recorded answer for '{task_key}'. "
                "Use the demo brief as is, or switch to a free model provider."
            )
        text = path.read_text()
        prompt = "".join(m["content"] for m in messages)
        return text, Usage(estimate_tokens(prompt), estimate_tokens(text), estimated=True)


def make_llm(
    provider: str,
    api_key: str = "",
    fast_model: str = "",
    smart_model: str = "",
    base_url: str = "",
    cache_dir: Optional[Path] = None,
    replay_dir: Optional[Path] = None,
) -> BaseLLM:
    provider = provider.lower()
    if provider == "demo":
        if replay_dir is None:
            raise LLMError("Demo mode needs the folder of recorded answers.")
        return ReplayLLM(replay_dir)
    preset = PRESETS.get(provider, {})
    key = api_key or (os.environ.get(preset.get("key_env", ""), "") if preset.get("key_env") else "")
    if provider not in ("ollama", "custom") and not key:
        raise LLMError(f"Add a free API key for {provider} (env {preset.get('key_env')}).")
    return OpenAICompatibleLLM(
        name=provider,
        base_url=base_url or preset.get("base_url", ""),
        api_key=key,
        fast_model=fast_model or os.environ.get("SECONDLOOK_FAST_MODEL", preset.get("fast", "")),
        smart_model=smart_model or os.environ.get("SECONDLOOK_SMART_MODEL", preset.get("smart", "")),
        cache_dir=cache_dir,
    )

"""Keys and the one Groq call everything goes through (from the take-home's helpers.py, made lazy so the app starts
without keys and a missing key is a clear error at the moment it's needed). Models and limits: docs/groq.md."""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

MAX_PROMPT_CHARS = 12_000
GROQ_URL = "https://api.groq.com/openai/v1"
# Each Groq model has its own per-minute token budget, so the roles are spread over three models.
SMALL = "openai/gpt-oss-20b"    # explore: fast, cheap, rough
STRONG = "openai/gpt-oss-120b"  # write, URL brief, audience panel, compare's naive baseline
JUDGE = "qwen/qwen3.8-27b"      # gate
MAX_WAIT = 120                  # wait out a 429 up to this long; longer means the daily limit is gone
USAGE: Counter[str] = Counter()  # calls, tokens and seconds waited, per model: for measuring a batch
_usage_lock = threading.Lock()
log = logging.getLogger("reels")


class MissingKey(RuntimeError):
    def __init__(self, name: str):
        super().__init__(f"{name} is not set. Add it to api/.env and restart the API.")


def key(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise MissingKey(name)
    return value


def strict(**fields: Any) -> dict:
    """A strict JSON schema object: every field required, nothing extra.
    A field is "str", "int", "bool", or a one-element list [schema] for an array."""
    types = {"str": {"type": "string"}, "int": {"type": "integer"}, "bool": {"type": "boolean"}}
    props = {}
    for name, kind in fields.items():
        props[name] = {"type": "array", "items": kind[0]} if isinstance(kind, list) else types[kind]
    return {"type": "object", "additionalProperties": False, "required": list(fields), "properties": props}


def llm(prompt: str, schema: dict | None = None, *, model: str, system: str | None = None,
        temperature: float = 1.0) -> Any:
    """Call a Groq model. Returns text, or a parsed dict if a JSON schema is given."""
    size = len(prompt) + len(system or "")
    if size > MAX_PROMPT_CHARS:
        raise ValueError(f"prompt is {size} chars; the cap is {MAX_PROMPT_CHARS}")
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    if schema is None:
        return chat(model, messages, temperature)
    try:
        return _parse_json(chat(model, messages, temperature, {
            "type": "json_schema", "json_schema": {"name": "output", "schema": schema, "strict": True}}))
    except Exception as e:
        if isinstance(e, (MissingKey, RateLimited)):
            raise
        hint = "\n\nReply with only a JSON object matching this JSON Schema, no prose:\n" + json.dumps(schema)
        return _parse_json(chat(model, messages[:-1] + [{"role": "user", "content": prompt + hint}], temperature))


class RateLimited(RuntimeError):
    pass


def chat(model: str, messages: list[dict], temperature: float, response_format: dict | None = None) -> str:
    """The network boundary for every LLM call. A 429 is waited out (Groq's retry-after), never turned into a
    failure, unless the wait is longer than MAX_WAIT (the daily limit)."""
    from openai import APIConnectionError, InternalServerError, OpenAI, RateLimitError

    client = OpenAI(api_key=key("GROQ_API_KEY"), base_url=GROQ_URL, max_retries=0, timeout=90)
    kwargs: dict[str, Any] = {"model": model, "messages": messages, "temperature": temperature}
    if model.startswith("openai/gpt-oss"):
        kwargs["reasoning_effort"] = "low"   # its reasoning tokens count against the per-minute budget
    if response_format:
        kwargs["response_format"] = response_format
    errors = 0
    while True:
        try:
            resp = client.chat.completions.create(**kwargs)
            break
        except RateLimitError as e:
            wait = float(e.response.headers.get("retry-after") or 5)
            if wait > MAX_WAIT:
                raise RateLimited(f"Groq's daily limit for {model} is used up; it frees up in about "
                                  f"{wait / 60:.0f} minutes.") from e
            log.info("Groq 429 on %s, waiting %.1fs", model, wait)
            _count(model, waited=wait)
            time.sleep(wait + 0.5)
        except (APIConnectionError, InternalServerError):
            errors += 1
            if errors >= 3:
                raise
            time.sleep(2 * errors)
    usage = resp.usage
    _count(model, calls=1, prompt=usage.prompt_tokens if usage else 0,
           completion=usage.completion_tokens if usage else 0)
    return resp.choices[0].message.content or ""


def _count(model: str, **amounts: float) -> None:
    with _usage_lock:
        for name, amount in amounts.items():
            USAGE[f"{model} {name}"] += amount


def _parse_json(text: str) -> Any:
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fenced:
        text = fenced.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise
        return json.loads(text[start:end + 1])

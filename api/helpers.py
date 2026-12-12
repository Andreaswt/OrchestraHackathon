"""Keys and the one OpenRouter call everything goes through (from the take-home's helpers.py, made lazy so the
app starts without keys and a missing key is a clear error at the moment it's needed)."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

MAX_PROMPT_CHARS = 12_000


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
    """Call an OpenRouter model. Returns text, or a parsed dict if a JSON schema is given."""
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
        if isinstance(e, MissingKey):
            raise
        hint = "\n\nReply with only a JSON object matching this JSON Schema, no prose:\n" + json.dumps(schema)
        return _parse_json(chat(model, messages[:-1] + [{"role": "user", "content": prompt + hint}], temperature))


def chat(model: str, messages: list[dict], temperature: float, response_format: dict | None = None) -> str:
    """The network boundary for every LLM call."""
    from openai import OpenAI

    client = OpenAI(api_key=key("OPENROUTER_API_KEY"), base_url="https://openrouter.ai/api/v1", max_retries=3)
    kwargs: dict[str, Any] = {"model": model, "messages": messages, "temperature": temperature}
    if response_format:
        kwargs["response_format"] = response_format
    resp = client.chat.completions.create(**kwargs)
    return resp.choices[0].message.content or ""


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

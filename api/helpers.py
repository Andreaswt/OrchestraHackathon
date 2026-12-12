"""API keys and the shared text completion client."""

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
OPENAI_URL = "https://api.openai.com/v1"
LLM_MODEL = "gpt-6-luna"
OPENAI_SPEND_ERRORS = {
    "credit_balance_exhausted": "The OpenAI organization linked to this key has no API credits available.",
    "organization_usage_limit_exceeded": "The OpenAI organization reached its approved API usage limit.",
    "organization_spend_limit_exceeded": "The OpenAI organization reached its API spending limit.",
    "project_spend_limit_exceeded": "The OpenAI project for this key reached its API spending limit.",
    "api_key_spend_limit_exceeded": "This OpenAI API key reached its spending limit.",
}
MAX_WAIT = 120                  # wait out a 429 up to this long; longer means the daily limit is gone
USAGE: Counter[str] = Counter()  # calls, tokens and seconds waited, per model: for measuring a batch
_usage_lock = threading.Lock()
log = logging.getLogger("reels")


class MissingKey(RuntimeError):
    def __init__(self, name: str, *, rejected: bool = False):
        message = (f"OpenAI rejected {name}. Check the key in api/.env." if rejected
                   else f"{name} is not set. Add it to api/.env and restart the API.")
        super().__init__(message)


def key(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise MissingKey(name)
    return value


def require_text_provider() -> None:
    key("OPENAI_API_KEY")


def strict(**fields: Any) -> dict:
    """A strict JSON schema object: every field required, nothing extra.
    A field is "str", "int", "bool", a one-element list [schema] for an array, or a schema dict."""
    types = {"str": {"type": "string"}, "int": {"type": "integer"}, "bool": {"type": "boolean"}}
    props = {}
    for name, kind in fields.items():
        props[name] = ({"type": "array", "items": kind[0]} if isinstance(kind, list)
                       else kind if isinstance(kind, dict) else types[kind])
    return {"type": "object", "additionalProperties": False, "required": list(fields), "properties": props}


def llm(prompt: str, schema: dict | None = None, *, system: str | None = None,
        temperature: float = 1.0) -> Any:
    """Return text or a parsed object matching the supplied JSON schema."""
    size = len(prompt) + len(system or "")
    if size > MAX_PROMPT_CHARS:
        raise ValueError(f"prompt is {size} chars; the cap is {MAX_PROMPT_CHARS}")
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    if schema is None:
        return chat(LLM_MODEL, messages, temperature)
    return _parse_json(chat(LLM_MODEL, messages, temperature, {
        "type": "json_schema", "json_schema": {"name": "output", "schema": schema, "strict": True}}))


class RateLimited(RuntimeError):
    pass


def chat(model: str, messages: list[dict], temperature: float, response_format: dict | None = None) -> str:
    options = {"response_format": response_format} if response_format else {}
    response = complete_text(model, messages, temperature, **options)
    return response.choices[0].message.content or ""


def complete_text(model: str, messages: list[dict], temperature: float, **options: Any) -> Any:
    """Use the configured OpenAI key and retry temporary API failures."""
    from openai import APIConnectionError, AuthenticationError, InternalServerError, OpenAI, PermissionDeniedError, RateLimitError

    budget = 1600 if options.get("response_format") else 350 if options.get("tools") else 96
    client = OpenAI(api_key=key("OPENAI_API_KEY"), base_url=OPENAI_URL, max_retries=0, timeout=90)
    kwargs: dict[str, Any] = {"model": model, "messages": messages, "temperature": temperature,
                              "reasoning_effort": "none", "max_completion_tokens": budget, **options}
    errors = 0
    rate_limits = 0
    while True:
        try:
            resp = client.chat.completions.create(**kwargs)
            break
        except (AuthenticationError, PermissionDeniedError):
            raise MissingKey("OPENAI_API_KEY", rejected=True) from None
        except RateLimitError as e:
            if e.type == "insufficient_quota" or e.code in OPENAI_SPEND_ERRORS or e.code in {"insufficient_quota", "billing_hard_limit_reached"}:
                log.warning("OpenAI quota denied: model=%s code=%s request=%s", model, e.code, e.request_id)
                raise RateLimited(OPENAI_SPEND_ERRORS.get(e.code, "OpenAI blocked this key because of an API quota or spending limit.")) from e
            wait = float(e.response.headers.get("retry-after") or 5)
            rate_limits += 1
            if wait > MAX_WAIT:
                minutes = max(1, round(wait / 60))
                raise RateLimited(f"OpenAI is rate limiting {model}. Try again in about {minutes} minutes.") from e
            if rate_limits >= 3:
                raise RateLimited("The model is busy. Try again in a moment.") from e
            log.info("OpenAI 429 on %s, waiting %.1fs", model, wait)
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
    return resp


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

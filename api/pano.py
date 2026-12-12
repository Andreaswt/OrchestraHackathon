"""PANO's browser OAuth, read-only MCP search, and public video catalog."""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import time
from functools import lru_cache
from html.parser import HTMLParser
from urllib.parse import urlencode, urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

ORIGIN = "https://pano.vasa.works"
MCP = "https://mcp.vasa.works/mcp"
VIDEO_CATALOG = ORIGIN + "/category/ad-creatives/video"
COOKIE = "reel_pano"
router = APIRouter(prefix="/pano")
pending: dict[str, tuple[float, str, str, str, str]] = {}
accounts: dict[str, tuple[float, str]] = {}
ITEM = re.compile(r"ad-creatives/[a-zA-Z0-9_-]+")


def media(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    url = urlsplit(value)
    return value if url.scheme == "https" and url.netloc == "images.vasa.works" else None


@router.get("/connect")
def connect(origin: str, project: str):
    address = urlsplit(origin)
    if address.scheme != "http" or address.netloc not in {"127.0.0.1:3123", "localhost:3123",
                                                         "127.0.0.1:3000", "localhost:3000",
                                                         "127.0.0.1:3100", "localhost:3100"} or address.path or address.query or address.fragment:
        raise HTTPException(400, "Open PANO sign-in from Reel Room.")
    if not re.fullmatch(r"[a-zA-Z0-9-]+", project):
        raise HTTPException(400, "Open a project to connect PANO.")
    callback = origin + "/pano-api/callback"
    try:
        registered = httpx.post(ORIGIN + "/api/oauth/register", timeout=15, json={
            "client_name": "Reel Room", "redirect_uris": [callback], "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code"], "response_types": ["code"], "scope": "mcp",
        })
        registered.raise_for_status()
        client_id = registered.json()["client_id"]
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise HTTPException(502, "PANO sign-in is temporarily unavailable.") from exc
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(32)
    now = time.monotonic()
    for expired in [key for key, item in pending.items() if item[0] <= now]:
        pending.pop(expired, None)
    pending[state] = (now + 600, client_id, verifier, callback, project)
    response = RedirectResponse(ORIGIN + "/oauth/authorize?" + urlencode({
        "response_type": "code", "client_id": client_id, "redirect_uri": callback, "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256", "scope": "mcp", "resource": MCP,
    }))
    response.set_cookie("reel_pano_state", state, max_age=600, httponly=True, samesite="lax", path="/pano-api")
    return response


@router.get("/callback")
def callback(request: Request, state: str = "", code: str = ""):
    if not secrets.compare_digest(state, request.cookies.get("reel_pano_state", "")) or not state:
        raise HTTPException(400, "Start the PANO sign-in again from Reel Room.")
    attempt = pending.pop(state, None)
    if not attempt or attempt[0] <= time.monotonic():
        raise HTTPException(400, "Start the PANO sign-in again from Reel Room.")
    _, client_id, verifier, callback_url, project = attempt
    target = callback_url.split("/pano-api/", 1)[0] + "/p/" + project
    if not code:
        return RedirectResponse(target + "?inspiration=sign-in")
    try:
        token = httpx.post(ORIGIN + "/api/oauth/token", timeout=15, data={
            "grant_type": "authorization_code", "code": code, "client_id": client_id, "redirect_uri": callback_url,
            "code_verifier": verifier, "resource": MCP,
        })
        token.raise_for_status()
        payload = token.json()
        session = secrets.token_urlsafe(32)
        lifetime = int(payload.get("expires_in") or 3600)
        now = time.monotonic()
        for expired in [key for key, item in accounts.items() if item[0] <= now]:
            accounts.pop(expired, None)
        accounts[session] = (now + lifetime, payload["access_token"])
    except (httpx.HTTPError, ValueError, KeyError):
        return RedirectResponse(target + "?inspiration=sign-in")
    response = RedirectResponse(target + "?inspiration=connected")
    response.set_cookie(COOKIE, session, max_age=lifetime, httponly=True, samesite="lax", path="/pano-api")
    response.delete_cookie("reel_pano_state", path="/pano-api")
    return response


class Catalog(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = {}
        self.current = None
        self.meta = {}
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "a":
            path = (values.get("href") or "").removeprefix("/item/")
            self.current = path if ITEM.fullmatch(path) else None
        elif tag == "img" and self.current and (image := media(values.get("src"))):
            self.items.setdefault(self.current, reference(self.current, values.get("alt") or "", image))
        elif tag == "span" and self.current in self.items:
            self.in_title = True
        elif tag == "meta":
            self.meta[values.get("property") or values.get("name")] = values.get("content")

    def handle_data(self, data):
        if self.in_title and self.current in self.items and data.strip():
            self.items[self.current]["title"] = data.strip()[:180]

    def handle_endtag(self, tag):
        if tag == "span":
            self.in_title = False
        if tag == "a":
            self.current = None
            self.in_title = False


def reference(item_id, title, image, description="", video=None):
    return {"id": item_id, "title": str(title)[:180], "image": media(image),
            "description": str(description or title)[:420], "video": media(video),
            "url": f"{ORIGIN}/item/{item_id}"}


@lru_cache(maxsize=48)
def public_page(url: str, time_slot: int) -> Catalog:
    page = httpx.get(url, timeout=12)
    page.raise_for_status()
    catalog = Catalog()
    catalog.feed(page.text)
    return catalog


def search_mcp(token: str, query: str) -> list[dict]:
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"}

    def rpc(client, method, params, number=None):
        payload = {"jsonrpc": "2.0", "method": method, "params": params}
        if number is not None:
            payload["id"] = number
        with client.stream("POST", MCP, json=payload, headers=headers) as response:
            response.raise_for_status()
            if session := response.headers.get("Mcp-Session-Id"):
                headers["Mcp-Session-Id"] = session
            if number is None:
                return {}
            if "text/event-stream" in response.headers.get("content-type", ""):
                for line in response.iter_lines():
                    if line.startswith("data:"):
                        result = json.loads(line[5:])
                        if result.get("id") == number:
                            break
                else:
                    raise ValueError("PANO did not return a tool result")
            else:
                result = json.loads(response.read())
            if result.get("error"):
                raise ValueError("PANO could not complete the request")
            return result.get("result") or {}

    with httpx.Client(timeout=20) as client:
        version = "2025-03-26"
        initialized = rpc(client, "initialize", {"protocolVersion": version, "capabilities": {},
                                                "clientInfo": {"name": "Reel Room", "version": "1.0"}}, 1)
        headers["MCP-Protocol-Version"] = initialized.get("protocolVersion", version)
        rpc(client, "notifications/initialized", {})
        tools = rpc(client, "tools/list", {}, 2).get("tools", [])
        search = next(tool for tool in tools if tool["name"] == "search_inspiration")
        schema = search.get("inputSchema", {}).get("properties", {})
        args = {"query": (query + " authentic short video ads").strip(), "category": "ad-creatives", "limit": 16,
                "filters": {"type": ["video"]}}
        result = rpc(client, "tools/call", {"name": search["name"],
                     "arguments": {key: value for key, value in args.items() if key in schema}}, 3)
    if result.get("isError"):
        raise ValueError("PANO search is unavailable")
    data = result.get("structuredContent")
    if not data:
        data = next((json.loads(block["text"]) for block in result.get("content", [])
                     if block.get("type") == "text" and block.get("text", "").lstrip().startswith(("{", "["))), {})
    if isinstance(data, dict):
        if data.get("error"):
            raise ValueError("PANO search is unavailable for this account")
        data = data.get("items") or data.get("results") or data.get("references") or data.get("matches") or []
    refs = []
    for row in data:
        if not isinstance(row, dict):
            continue
        item = str(row.get("id") or "").removeprefix("/item/").removeprefix(ORIGIN + "/item/")
        if "/" not in item:
            item = "ad-creatives/" + item
        if ITEM.fullmatch(item):
            refs.append(reference(item, row.get("title") or row.get("name") or "Ad reference",
                                  row.get("image_url"), row.get("description") or row.get("why"), row.get("video_url")))
    return refs


@router.get("/references")
def references(request: Request, q: str = "", suggested: str = ""):
    query = q.strip()[:120]
    account = accounts.get(request.cookies.get(COOKIE, ""))
    connected = bool(account and account[0] > time.monotonic())
    if connected and account:
        try:
            results = search_mcp(account[1], query or suggested.strip()[:120])
            if results:
                return {"source": "mcp", "connected": True, "items": results}
        except (httpx.HTTPError, ValueError, KeyError, StopIteration, TypeError):
            pass
    try:
        items = list(public_page(VIDEO_CATALOG, int(time.time() // 900)).items.values())
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Couldn’t load PANO references. Try again.") from exc
    if query:
        terms = set(re.findall(r"[\w-]+", query.casefold())) - {"a", "and", "with", "the", "for"}
        items = [item for item in items if terms.intersection(
            re.findall(r"[\w-]+", f"{item['title']} {item['description']}".casefold())
        )]
    return {"source": "public", "connected": connected, "items": items[:24]}


@router.get("/preview")
def preview(item: str):
    if not ITEM.fullmatch(item):
        raise HTTPException(404, "This reference is unavailable.")
    try:
        info = public_page(f"{ORIGIN}/item/{item}", int(time.time() // 900)).meta
    except httpx.HTTPError:
        return {"video": None, "description": None}
    return {"video": media(info.get("og:video:secure_url") or info.get("og:video")),
            "description": (info.get("description") or "")[:420] or None}

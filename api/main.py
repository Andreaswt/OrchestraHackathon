"""The API, exactly as CONTRACT.md. Run: uv run uvicorn main:app --port 8000"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

import audience
import db
import harness
import render
import website
from helpers import MissingKey, key

log = logging.getLogger("reels")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):  # type: ignore[no-untyped-def]
    db.init()
    yield


app = FastAPI(title="Reels agent", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(MissingKey)
async def missing_key(_: Request, e: MissingKey) -> JSONResponse:
    return JSONResponse({"detail": str(e)}, status_code=503)


@app.exception_handler(RequestValidationError)
async def bad_request(_: Request, e: RequestValidationError) -> JSONResponse:
    parts = [f"{'.'.join(str(x) for x in err['loc'] if x != 'body') or 'body'}: {err['msg']}" for err in e.errors()]
    return JSONResponse({"detail": "Invalid request. " + "; ".join(parts)}, status_code=422)


def background(name: str, job: Callable[[], None]) -> None:
    def run() -> None:
        try:
            job()
        except Exception:
            log.exception("%s failed", name)
    threading.Thread(target=run, name=name, daemon=True).start()


def project_or_404(pid: str) -> dict[str, Any]:
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, f"No project with id {pid}.")
    return project


def idea_or_404(iid: str) -> dict[str, Any]:
    idea = db.get_idea(iid)
    if not idea:
        raise HTTPException(404, f"No idea with id {iid}.")
    return idea


# ------------------------------------------------------------------ projects

class NewProject(BaseModel):
    name: str
    brief: str | None = None
    url: str | None = None


@app.get("/projects")
def list_projects() -> list[dict[str, Any]]:
    return db.list_projects()


@app.post("/projects", status_code=201)
def create_project(body: NewProject) -> dict[str, Any]:
    name, brief, url = body.name.strip(), (body.brief or "").strip(), (body.url or "").strip()
    if not name:
        raise HTTPException(422, "Give the project a name.")
    if bool(brief) == bool(url):
        raise HTTPException(422, "Send either a brief or a url, not both and not neither.")
    if brief:
        return db.create_project(name, brief, None, [])
    if "://" not in url:
        url = "https://" + url
    key("FIRECRAWL_API_KEY"), key("OPENROUTER_API_KEY")   # fail fast, before any paid call
    try:
        brief, words = website.brief_from_url(name, url)
    except website.ScrapeError as e:
        raise HTTPException(502, str(e))
    return db.create_project(name, brief, url, words)


@app.get("/projects/{pid}")
def get_project(pid: str) -> dict[str, Any]:
    return project_or_404(pid)


# ------------------------------------------------------------------ ideas

class Generate(BaseModel):
    count: int = 10


def plain(e: Exception) -> str:
    """An exception as one sentence a founder can act on."""
    status = getattr(e, "status_code", None)
    if status == 401:
        return "OpenRouter rejected OPENROUTER_API_KEY. Check the key in api/.env."
    if status == 402:
        return "The OpenRouter account is out of credit."
    if status == 429:
        return "OpenRouter is rate-limiting us. Wait a minute and try again."
    return str(e)[:300] or type(e).__name__


def project_job(pid: str, flag: str, what: str, work: Callable[[], str | None]) -> None:
    """Run work() in the background with the project's flag set. work returns a problem worth showing (or None);
    if it raises, the error becomes "<what> failed: <reason>". Either way it lands on Project.error."""
    def run() -> None:
        error = None
        try:
            error = work()
        except Exception as e:
            log.exception("%s failed for project %s", what, pid)
            error = f"{what} failed: {plain(e)}"
        finally:
            db.end_job(pid, flag, error)
    threading.Thread(target=run, name=f"{flag}:{pid}", daemon=True).start()


@app.post("/projects/{pid}/generate", status_code=202)
def generate(pid: str, body: Generate | None = None) -> dict[str, Any]:
    project = project_or_404(pid)
    count = (body or Generate()).count
    if not 1 <= count <= 50:
        raise HTTPException(422, "count must be between 1 and 50.")
    key("OPENROUTER_API_KEY")
    if not db.start_job(pid, "generating"):
        raise HTTPException(409, "Ideas are already being generated for this project. Wait for it to finish.")

    def work() -> str | None:
        made = 0
        for idea in harness.generate(project["brief"], project["words"], db.idea_memory(pid), count):
            db.add_idea(pid, idea)
            made += 1
        if made < count:
            return (f"Made {made} of {count} ideas: the rest were too close to earlier ones or off-brief. "
                    "Generate again, or widen the brief.")
        return None

    project_job(pid, "generating", "Generating ideas", work)
    return project_or_404(pid)


@app.get("/projects/{pid}/ideas")
def list_ideas(pid: str) -> list[dict[str, Any]]:
    project_or_404(pid)
    return db.list_ideas(pid)


@app.post("/projects/{pid}/audience", status_code=202)
def score_audience(pid: str) -> dict[str, Any]:
    project = project_or_404(pid)
    if project["testing"]:
        raise HTTPException(409, "An audience test is already running for this project.")
    todo = [i for i in db.list_ideas(pid) if i["audience"] is None]
    if not todo:
        return project
    key("OPENROUTER_API_KEY")
    if not db.start_job(pid, "testing"):
        raise HTTPException(409, "An audience test is already running for this project.")

    def work() -> str | None:
        failed = []
        for iid, result in audience.score_all(project["brief"], todo):
            if isinstance(result, Exception):
                log.warning("audience test failed for idea %s: %s", iid, result)
                failed.append(result)
            else:
                db.update_idea(iid, audience=result)
        if failed:
            return (f"Couldn't score {len(failed)} of {len(todo)} ideas ({plain(failed[0])}). "
                    "Run the audience test again to retry them.")
        return None

    project_job(pid, "testing", "The audience test", work)
    return project_or_404(pid)


class IdeaStatus(BaseModel):
    status: Literal["new", "approved", "rejected"]


@app.patch("/ideas/{iid}")
def set_status(iid: str, body: IdeaStatus) -> dict[str, Any]:
    idea_or_404(iid)
    return db.update_idea(iid, status=body.status)  # type: ignore[return-value]


@app.post("/ideas/{iid}/render")
def start_render(iid: str) -> dict[str, Any]:
    idea = idea_or_404(iid)
    if idea["status"] != "approved":
        raise HTTPException(409, "Approve this idea before rendering it.")
    if idea["render"] and idea["render"]["status"] == "running":
        raise HTTPException(409, "This idea is already rendering.")
    key("FAL_KEY")
    if not db.start_render(iid):
        raise HTTPException(409, "This idea is already rendering.")

    def job() -> None:
        try:
            url = render.render(idea["concept"])
            db.update_idea(iid, render={"status": "done", "video_url": url, "error": None})
        except Exception as e:
            db.update_idea(iid, render={"status": "failed", "video_url": None, "error": str(e)[:300]})
            raise

    background(f"render:{iid}", job)
    return db.get_idea(iid)  # type: ignore[return-value]

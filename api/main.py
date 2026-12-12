"""The API, exactly as CONTRACT.md (v2). Run: uv run uvicorn main:app --port 8123"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, HttpUrl

import httpx

import agent
import db
import drafts
import downloads
import pipeline
import pano
import website
from helpers import MissingKey, RateLimited, key, require_text_provider

log = logging.getLogger("reels")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):  # type: ignore[no-untyped-def]
    db.init()
    pipeline.weekly_loop()
    yield


app = FastAPI(title="ReelLab", lifespan=lifespan)
app.include_router(pano.router)
app.add_middleware(CORSMiddleware, allow_origins=[f"http://{host}:{port}" for host in ("localhost", "127.0.0.1")
                                                  for port in (3000, 3100, 3123)],
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(MissingKey)
async def missing_key(_: Request, e: MissingKey) -> JSONResponse:
    return JSONResponse({"detail": str(e)}, status_code=503)


@app.exception_handler(RateLimited)
async def rate_limited(_: Request, e: RateLimited) -> JSONResponse:
    return JSONResponse({"detail": str(e)}, status_code=503)


@app.exception_handler(RequestValidationError)
async def bad_request(_: Request, e: RequestValidationError) -> JSONResponse:
    parts = [f"{'.'.join(str(x) for x in err['loc'] if x != 'body') or 'body'}: {err['msg']}" for err in e.errors()]
    return JSONResponse({"detail": "Invalid request. " + "; ".join(parts)}, status_code=422)


def found(thing: dict[str, Any] | None, what: str, id: str) -> dict[str, Any]:
    if not thing:
        raise HTTPException(404, f"No {what} with id {id}.")
    return thing


# ------------------------------------------------------------------ brands

class Text(BaseModel):
    text: str


class ImageReference(BaseModel):
    image: HttpUrl
    url: HttpUrl
    title: str = Field(max_length=140)


class Draft(BaseModel):
    name: str
    url: str | None = None
    brief: str
    words: list[str] = []
    summary: str = ""
    images: list[ImageReference] = Field(default_factory=list, max_length=4)


class NewBrand(BaseModel):
    draft: Draft
    project_name: str


class NewProject(BaseModel):
    name: str
    angle: str = ""


@app.get("/brands")
def list_brands() -> list[dict[str, Any]]:
    return db.list_brands()


@app.post("/drafts")
def make_draft(body: Text) -> dict[str, Any]:
    text = body.text.strip()
    if not text:
        raise HTTPException(422, "Paste their website or tell me about the brand.")
    require_text_provider()
    if drafts.find_url(text):
        key("FIRECRAWL_API_KEY")   # fail fast, before any paid call
    try:
        return drafts.make(text)
    except website.ScrapeError as e:
        raise HTTPException(502, str(e))


@app.post("/brands", status_code=201)
def create_brand(body: NewBrand) -> dict[str, Any]:
    d = body.draft
    if not d.name.strip() or not d.brief.strip() or not body.project_name.strip():
        raise HTTPException(422, "A brand needs a name and a brief, and its first project a name.")
    images = [image.model_dump(mode="json") for image in d.images]
    bid = db.create_brand(d.name.strip(), d.url, d.brief.strip() + drafts.image_context(images), d.words)
    project = db.create_project(bid, body.project_name.strip(), "")
    if images:
        db.add_message(project["id"], "assistant", "", drafts.image_steps(images))
    return db.get_brand(bid)  # type: ignore[return-value]


@app.post("/brands/{bid}/projects", status_code=201)
def create_project(bid: str, body: NewProject) -> dict[str, Any]:
    found(db.get_brand(bid), "brand", bid)
    if not body.name.strip():
        raise HTTPException(422, "Give the project a name.")
    return db.create_project(bid, body.name.strip(), body.angle.strip())


# ------------------------------------------------------------------ projects

class ProjectPatch(BaseModel):
    rules: pipeline.RulesPatch | None = None
    name: str | None = None
    angle: str | None = None


@app.get("/projects/{pid}")
def get_project(pid: str) -> dict[str, Any]:
    return found(db.get_project(pid), "project", pid)


@app.patch("/projects/{pid}")
def patch_project(pid: str, body: ProjectPatch) -> dict[str, Any]:
    found(db.get_project(pid), "project", pid)
    if body.name is not None and not body.name.strip():
        raise HTTPException(422, "The project name can't be empty.")
    if body.rules:
        pipeline.apply_rules(pid, body.rules)
    return db.update_project(pid, **{k: v.strip() for k, v in (("name", body.name), ("angle", body.angle))
                                     if v is not None})  # type: ignore[return-value]


@app.get("/projects/{pid}/messages")
def list_messages(pid: str) -> list[dict[str, Any]]:
    found(db.get_project(pid), "project", pid)
    return db.list_messages(pid)


class ChatRequest(Text):
    idea_id: str | None = None
    version: int | None = None
    revise: bool = False
    refine: dict[str, int] | None = None


@app.post("/projects/{pid}/messages")
def send_message(pid: str, body: ChatRequest) -> list[dict[str, Any]]:
    project = found(db.get_project(pid), "project", pid)
    if not body.text.strip():
        raise HTTPException(422, "Write a message first.")
    if body.refine:
        require_text_provider()
        ideas = [idea for idea in db.list_ideas(pid)
                 if idea["id"] in body.refine
                 and body.refine[idea["id"]] == len(idea.get("revisions") or [idea])
                 and (idea["render"] or {}).get("status") not in ("done", "running")]
        if not ideas:
            raise HTTPException(409, "Select current drafts from this project to refine.")
        user = db.add_message(pid, "user", body.text.strip())
        reply = db.add_message(pid, "assistant", f"Refining {len(ideas)} selected drafts and testing them again.")
        if not pipeline.start_job(pid, reply["id"], lambda cancelled: pipeline.refine_selection(
                pid, reply["id"], ideas, body.text.strip(), cancelled)):
            db.update_message(reply["id"], text="Wait for the current draft job to finish.")
            return [user, db.get_message(reply["id"])]
        return [user, reply]
    if body.idea_id:
        idea = found(db.get_idea(body.idea_id), "idea", body.idea_id)
        if idea["project_id"] != pid:
            raise HTTPException(404, "Reel not found in this project.")
        versions = idea.get("revisions") or [db.version(idea)]
        if not body.version or not 1 <= body.version <= len(versions):
            raise HTTPException(409, "Select a saved version.")
        try:
            return agent.reel_chat(idea, versions[body.version-1], body.version, body.text.strip(), body.revise)
        except (MissingKey, RateLimited):
            raise
        except Exception as e:
            raise HTTPException(502, pipeline.plain(e)) from e
    if drafts.COUNT_ONLY.fullmatch(body.text):
        return prepare_brief(pid, BriefRequest(text=body.text))
    try:
        duration = drafts.duration_edit(body.text)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if duration is not None:
        if project["stage"]:
            raise HTTPException(409, "Wait for the current draft job to finish before changing the video length.")
        if db.get_draft_brief(pid):
            return prepare_brief(pid, BriefRequest(text=body.text))
        pipeline.apply_rules(pid, pipeline.RulesPatch(video_duration=duration))
        unit = "second" if duration == 1 else "seconds"
        return [db.add_message(pid, "user", body.text.strip()),
                db.add_message(pid, "assistant", f"Future videos are set to **{duration} {unit} per video**.")]
    try:
        return agent.respond(pid, body.text.strip())
    except (MissingKey, RateLimited):
        raise
    except Exception as e:
        log.exception("chat failed for project %s", pid)
        raise HTTPException(502, f"The assistant couldn't answer: {pipeline.plain(e)}")


class BriefReference(BaseModel):
    title: str = Field(max_length=180)
    description: str = Field(max_length=420)


class BriefRequest(Text):
    fresh: bool = False
    references: list[BriefReference] = Field(default_factory=list, max_length=6)


class BriefApproval(BaseModel):
    message_id: str


@app.post("/projects/{pid}/brief")
def prepare_brief(pid: str, body: BriefRequest) -> list[dict[str, Any]]:
    project = found(db.get_project(pid), "project", pid)
    brand = found(db.get_brand(project["brand_id"]), "brand", project["brand_id"])
    if not body.text.strip():
        raise HTTPException(422, "Describe what you want to make.")
    try:
        return drafts.project_brief(project, brand, body.text.strip(), fresh=body.fresh,
                                    references=[reference.model_dump() for reference in body.references])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except website.ScrapeError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/projects/{pid}/brief/approve", status_code=202)
def approve_brief(pid: str, body: BriefApproval) -> dict[str, Any]:
    project = found(db.get_project(pid), "project", pid)
    brief = db.get_draft_brief(pid)
    if not brief or brief["message_id"] != body.message_id:
        raise HTTPException(409, "Open the latest brief to approve it.")
    if not brief["count"]:
        raise HTTPException(422, "Say how many drafts you want before approving.")
    if project["stage"]:
        raise HTTPException(409, "Wait for the current draft job to finish.")
    require_text_provider()
    approved_message = db.get_message(brief["message_id"])
    images = drafts.message_images(approved_message)
    message = db.add_message(pid, "assistant", f"Generating and audience testing {brief['count']} drafts.")
    if not pipeline.start(pid, message["id"], draft_count=brief["count"], drafts_only=True,
                          approved_brief=brief["brief"] + drafts.image_context(images), brief_id=body.message_id):
        db.update_message(message["id"], text="The brief changed or a draft job is already running.")
        raise HTTPException(409, "Review the latest brief and try again.")
    return db.get_project(pid)


@app.post("/projects/{pid}/stop")
def stop_draft_job(pid: str) -> dict[str, bool]:
    found(db.get_project(pid), "project", pid)
    return {"stopping": pipeline.request_stop(pid)}


@app.post("/projects/{pid}/batch", status_code=202)
def start_batch(pid: str, drafts_only: bool = False) -> dict[str, Any]:
    project = found(db.get_project(pid), "project", pid)
    if project["stage"]:
        raise HTTPException(409, "A batch is already running for this project. Wait for it to finish.")
    require_text_provider()
    message = db.add_message(pid, "assistant", "Generating drafts, then testing them with the audience." if drafts_only else "Running a new batch.")
    if not pipeline.start(pid, message["id"], drafts_only=drafts_only):
        raise HTTPException(409, "A batch is already running for this project. Wait for it to finish.")
    return db.get_project(pid)  # type: ignore[return-value]


# ------------------------------------------------------------------ ideas

class Decision(BaseModel):
    decision: Literal["post_ready", "sent_back"] | None


@app.get("/projects/{pid}/ideas")
def list_ideas(pid: str) -> list[dict[str, Any]]:
    found(db.get_project(pid), "project", pid)
    return db.list_ideas(pid)


@app.patch("/ideas/{iid}")
def decide(iid: str, body: Decision) -> dict[str, Any]:
    found(db.get_idea(iid), "idea", iid)
    return db.update_idea(iid, decision=body.decision)  # type: ignore[return-value]


render_pool = ThreadPoolExecutor(max_workers=5, thread_name_prefix="manual-render")


class VideoSelection(BaseModel):
    versions: dict[str, int]


class RenderSelection(VideoSelection):
    rerender: bool = False


@app.post("/videos/download")
def download_videos(body: VideoSelection) -> StreamingResponse:
    if not body.versions:
        raise HTTPException(422, "Select finished videos to download.")
    try:
        output = downloads.archive(downloads.entries(body.versions))
    except downloads.DownloadError as exc:
        raise HTTPException(409, str(exc)) from exc
    except httpx.HTTPError as exc:
        log.warning("Download could not fetch a selected video: %s", type(exc).__name__)
        raise HTTPException(502, "A selected video couldn’t be downloaded. Try again.") from exc

    def chunks():
        with output:
            yield from iter(lambda: output.read(256 * 1024), b"")

    return StreamingResponse(chunks(), media_type="application/zip",
                             headers={"Content-Disposition": 'attachment; filename="reel-room-videos.zip"'})


@app.post("/renders", status_code=202)
def render_selection(body: RenderSelection) -> dict[str, list[str]]:
    key("FAL_KEY")
    queued, skipped = [], []
    for iid, version in body.versions.items():
        if db.start_render(iid, version, rerender=body.rerender):
            render_pool.submit(pipeline.render_and_test, iid)
            queued.append(iid)
        else:
            skipped.append(iid)
    return {"queued": queued, "skipped": skipped}


@app.post("/ideas/{iid}/render")
def start_render(iid: str, rerender: bool = False) -> dict[str, Any]:
    idea = found(db.get_idea(iid), "idea", iid)
    if not rerender and idea["render"] and idea["render"]["status"] == "done":
        raise HTTPException(409, "This version is already rendered. Revise it before rendering again.")
    if idea["render"] and idea["render"]["status"] == "running":
        raise HTTPException(409, "This idea is already rendering.")
    key("FAL_KEY")
    if not db.start_render(iid, len(idea.get("revisions") or [idea]) if rerender else None, rerender=rerender):
        raise HTTPException(409, "This reel changed or its project is busy. Try again when it is idle.")
    render_pool.submit(pipeline.render_and_test, iid)
    return db.get_idea(iid)  # type: ignore[return-value]


class AudienceSelection(BaseModel):
    idea_ids: list[str] = Field(min_length=1)


def start_audience_retest(pid: str, ideas: list[dict[str, Any]]) -> dict[str, Any]:
    project = found(db.get_project(pid), "project", pid)
    if project["stage"] or any((idea["render"] or {}).get("status") == "running" for idea in ideas):
        raise HTTPException(409, "Wait for the current work to finish, then retest the drafts.")
    require_text_provider()
    label = f"**{ideas[0]['hook']}**" if len(ideas) == 1 else f"{len(ideas)} selected drafts"
    message = db.add_message(pid, "assistant", f"Retesting {label} with the audience.")
    if not pipeline.start_job(pid, message["id"], lambda cancelled: pipeline.retest_drafts(ideas, message["id"], cancelled)):
        db.update_message(message["id"], text="Wait for the current work to finish, then retest the drafts.")
        raise HTTPException(409, "Wait for the current work to finish, then retest the drafts.")
    return db.get_project(pid)


@app.post("/projects/{pid}/audience", status_code=202)
def retest_selected_audience(pid: str, body: AudienceSelection) -> dict[str, Any]:
    found(db.get_project(pid), "project", pid)
    selected = set(body.idea_ids)
    ideas = [idea for idea in db.list_ideas(pid) if idea["id"] in selected]
    if len(ideas) != len(selected):
        raise HTTPException(422, "Select drafts from the current project to retest.")
    return start_audience_retest(pid, ideas)


@app.post("/ideas/{iid}/audience", status_code=202)
def retest_audience(iid: str) -> dict[str, Any]:
    idea = found(db.get_idea(iid), "idea", iid)
    return start_audience_retest(idea["project_id"], [idea])


@app.post("/ideas/{iid}/improve")
def improve(iid: str) -> dict[str, Any]:
    idea = found(db.get_idea(iid), "idea", iid)
    project = found(db.get_project(idea["project_id"]), "project", idea["project_id"])
    if project["stage"] or (idea["render"] or {}).get("status") == "running":
        raise HTTPException(409, "Wait for the batch or render to finish.")
    require_text_provider()
    try:
        saved = pipeline.improve(idea)
    except (RateLimited, MissingKey):
        raise
    except Exception as e:
        raise HTTPException(502, pipeline.plain(e)) from e
    if not saved:
        raise HTTPException(409, "This script changed. Reopen it to see the latest version.")
    return db.get_idea(iid)

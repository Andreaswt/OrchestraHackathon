"""The batch: ideas -> script test -> render the strongest -> video test, in one background thread per project.
It moves project.stage along and ticks off the steps of the assistant message that started it. Also the rules
(validation and the chat-friendly lines saying what changed) and the weekly loop that starts Monday batches."""

from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

import audience
import db
import harness
import render
from draft_map import DraftMap
from helpers import key, llm, require_text_provider, strict

log = logging.getLogger("reels")
VERDICTS = {"stops": 1.0, "maybe": 0.5, "scrolls": 0.0}


def plain(e: Exception) -> str:
    """An exception as one sentence a founder can act on."""
    if getattr(e, "status_code", None) == 401:
        return "OpenAI rejected OPENAI_API_KEY. Check the key in api/.env."
    return str(e)[:300] or type(e).__name__


# ------------------------------------------------------------------ rules

class RulesPatch(BaseModel):
    """Partial Rules. Used by PATCH /projects/{id} and by the chat agent's set_rules tool."""
    model_config = ConfigDict(extra="forbid")
    seeds: Literal["brand+wild", "brand", "wild"] | None = None
    ideas_per_batch: int | None = Field(None, ge=1, le=50)
    render_above: int | None = Field(None, ge=0, le=100)
    max_renders: int | None = Field(None, ge=0, le=20)
    video_duration: int | None = Field(None, strict=True, ge=render.MIN_DURATION, le=render.MAX_DURATION)
    test_videos: bool | None = None
    post_above: int | None = Field(None, ge=0, le=100)
    weekly: bool | None = None


SEED_NAMES = {"brand+wild": "brand + wild", "brand": "brand only", "wild": "wild only"}


def rule_line(name: str, value: Any) -> str:
    """One checklist line for the chat, saying what a rule is now."""
    return {
        "seeds": lambda v: f"Seed words: {SEED_NAMES[v]}",
        "ideas_per_batch": lambda v: f"{v} ideas per batch",
        "render_above": lambda v: f"Render threshold set to {v}%",
        "max_renders": lambda v: f"Max {v} renders per batch",
        "video_duration": lambda v: f"Video length set to {v} sec",
        "test_videos": lambda v: "Estimate retention from the concept" if v else "Videos are no longer tested",
        "post_above": lambda v: f"Post-ready when the video scores above {v}%",
        "weekly": lambda v: "A new batch every Monday at 9:00" if v else "Weekly batches are off",
    }[name](value)


def next_monday_9(now: datetime | None = None) -> datetime:
    """The next Monday 09:00, local time (today, if it's Monday before 9)."""
    now = (now or datetime.now()).astimezone()
    monday = (now + timedelta(days=(7 - now.weekday()) % 7)).replace(hour=9, minute=0, second=0, microsecond=0)
    return monday if monday > now else monday + timedelta(days=7)


def apply_rules(pid: str, patch: RulesPatch) -> tuple[dict[str, Any], list[str]]:
    """Save the changed rules. Returns the project and one line per rule that actually changed."""
    project = db.get_project(pid)
    assert project
    old, changes = project["rules"], patch.model_dump(exclude_none=True)
    rules = {**old, **changes}
    fields: dict[str, Any] = {"rules": rules}
    if rules["weekly"] != old["weekly"] or (rules["weekly"] and not project["next_batch_at"]):
        fields["next_batch_at"] = next_monday_9().isoformat() if rules["weekly"] else None
    lines = [rule_line(k, v) for k, v in changes.items() if old.get(k) != v]
    return db.update_project(pid, **fields), lines  # type: ignore[return-value]


# ------------------------------------------------------------------ audience tests

def as_test(result: dict[str, Any]) -> dict[str, Any]:
    """audience.py's result as a contract Test. The one place that knows audience.py's output shape: quotes with
    persona and text, and (since the quality fixes) a verdict per quote."""
    fallback = "stops" if result["score"] >= 60 else "scrolls"
    reactions = [{"persona": str(q.get("persona", "")), "text": str(q.get("text") or q.get("reaction") or ""),
                  "verdict": q.get("verdict") if q.get("verdict") in VERDICTS else fallback, "at": None}
                 for q in result.get("quotes") or []]
    return {"score": int(result["score"]), "reactions": reactions, "source": "simulated"}


VIDEO_SCHEMA = strict(reactions=[strict(persona="str", verdict="str", at="str", reaction="str")])


def video_test(panel: list[dict[str, str]], idea: dict[str, Any]) -> dict[str, Any]:
    """Estimate retention from the scene and the rendered reel's duration."""
    duration = (idea["render"] or {}).get("duration", render.DEFAULT_DURATION)
    people = "\n".join(f"- {p['name']}: {p['about']}" for p in panel)
    prompt = (f"These people are scrolling their TikTok / Reels feed:\n{people}\n\nThis finished {duration}-second reel plays:\n"
              f"On-screen hook: {idea['hook']}\nWhat you see: {idea['concept']}\nCaption: {idea['caption']}\n\n"
              "Answer honestly as each person, in their own voice. verdict: \"stops\" (watches to the end), "
              "\"maybe\" (watches a few seconds, then goes) or \"scrolls\" (gone straight away). at: the moment they "
              f"decided, \"0:00\" to \"0:{duration:02d}\". reaction: one short sentence, what they'd think or say.\n"
              'Return JSON: {"reactions": [{"persona": str, "verdict": "stops" | "maybe" | "scrolls", "at": "0:01", '
              '"reaction": str}, ...]} with one entry per person, in order.')
    found = llm(prompt, VIDEO_SCHEMA, temperature=0.7).get("reactions", [])
    reactions = [{"persona": str(r.get("persona", "")), "text": str(r.get("reaction", "")), "verdict": r["verdict"],
                  "at": r["at"] if re.fullmatch(r"0:[0-5]\d", str(r.get("at")))
                  and int(r["at"][2:]) <= duration else None}
                 for r in found if isinstance(r, dict) and r.get("verdict") in VERDICTS][:len(panel)]
    if not reactions:
        raise RuntimeError("The panel returned no reactions to the video.")
    score = round(100 * sum(VERDICTS[r["verdict"]] for r in reactions) / len(reactions))
    return {"score": score, "reactions": reactions, "source": "simulated"}


# ------------------------------------------------------------------ steps of the assistant message

class Steps:
    """The live checklist of one assistant message: add a running step, finish it with its final label."""

    def __init__(self, mid: str, cancelled: threading.Event | None = None) -> None:
        self.cancelled = cancelled
        self.mid = mid
        self.steps: list[dict[str, Any]] = (db.get_message(mid) or {}).get("steps", [])

    def run(self, label: str) -> None:
        self.steps.append({"label": label, "done": False})
        self.save()

    def done(self, label: str, report: dict | None = None) -> None:
        if self.steps and not self.steps[-1]["done"]:
            self.steps[-1].update(label=label, done=True)
            self.steps[-1].pop("substep", None)
        else:
            self.steps.append({"label": label, "done": True})
        if report:
            self.steps[-1]["report"] = report
        self.save()

    def substep(self, label: str) -> None:
        if self.steps and not self.steps[-1]["done"]:
            self.steps[-1]["substep"] = label
            self.save()

    def save(self) -> None:
        with _jobs_lock:
            if self.cancelled is None or not self.cancelled.is_set():
                db.update_message(self.mid, steps=self.steps)

    def stop(self, why: str) -> None:
        """A step failed: drop the unfinished line and say why in the message."""
        self.steps = [s for s in self.steps if s["done"]]
        message = db.get_message(self.mid)
        db.update_message(self.mid, text=f"{message['text']}\n\nThat stopped: {why}" if message else None,
                          steps=self.steps)


# ------------------------------------------------------------------ the batch

_generate_lock = threading.Lock()


def write_ideas(brief: str, words: list[str], memory: list[dict], n: int, seeds: str,
                include_vectors: bool = False) -> Iterator[dict]:
    """harness.generate with seed words per rules.seeds: brand+wild = its ~70/30 mix, brand = site words only,
    wild = random nouns only. One generation at a time because "brand" sets the harness's word share for this run."""
    with _generate_lock:
        share = harness.PROJECT_WORD_SHARE
        harness.PROJECT_WORD_SHARE = 1.0 if seeds == "brand" else share
        try:
            options = {"include_vectors": True} if include_vectors else {}
            yield from harness.generate(brief, [] if seeds == "wild" else words, memory, n, **options)
        finally:
            harness.PROJECT_WORD_SHARE = share


def campaign_brief(brand: dict[str, Any], project: dict[str, Any]) -> str:
    angle = project["angle"].strip()
    brief = brand["brief"].strip() + (f"\n\n**This campaign:** {angle}" if angle else "")
    duration = project["rules"]["video_duration"]
    return brief + f"\n\n**Video length:** {duration} seconds. {render.pacing_for(duration)}"


def rewrite_draft(brief: str, idea: dict, instruction: str, source: dict | None = None) -> dict:
    prompt = (f"Revise this vertical reel for the brief, including its target duration. Keep its premise but address the panel feedback. "
              f"Respect all brand restrictions. Return JSON with hook, concept, caption, and change (one sentence "
              f"explaining the edit). Brief: {brief}\nOriginal: {source or db.version(idea)}\nRequested changes: {instruction}")
    rewrite = llm(prompt, strict(hook="str", concept="str", caption="str", change="str"))
    if not all(str(rewrite.get(k) or "").strip() for k in ("hook", "concept", "caption", "change")):
        raise ValueError("Incomplete revision. Try again.")
    if not instruction and rewrite["concept"] == idea["concept"]:
        raise ValueError("The concept did not change. Try again.")
    checks = harness.gate(brief, [rewrite])
    if not checks or not checks[0].get("on_brief") or any(checks[0].get(k, True) for k in
                                                          ("violates", "invents", "garbled", "weird")):
        raise ValueError("Revision failed the quality check. The original is unchanged.")
    return rewrite


def improve(idea: dict, instruction: str = "", source: dict | None = None, *, cancelled: threading.Event | None = None) -> bool:
    project = db.get_project(idea["project_id"])
    assert project and (cancelled is not None or not project["stage"])
    brief = campaign_brief(db.get_brand(project["brand_id"]), project)
    rewrite = rewrite_draft(brief, idea, instruction, source)
    test = as_test(audience.react(audience.personas(brief), rewrite))
    with _jobs_lock:
        return (cancelled is None or not cancelled.is_set()) and db.save_revision(idea, rewrite, test)


MAX_AUDIENCE_PASSES = 5


def audience_review(brief: str, idea: dict, initial: dict, panel: list[dict[str, str]], threshold: int,
                    steps: Steps, stopped: Callable[[], bool],
                    on_attempt: Callable[[dict, bool], None] | None = None) -> tuple[dict | None, dict]:
    """Keep a rewrite only if the same audience gives it a better result."""
    best, best_test, rewrite = idea, initial, None
    attempts = 0
    while best_test["score"] < threshold and attempts < MAX_AUDIENCE_PASSES and not stopped():
        attempts += 1
        steps.substep(f"Improving and retesting a draft · pass {attempts} of {MAX_AUDIENCE_PASSES}")
        try:
            source = {**db.version(best), "feedback": best_test}
            candidate = rewrite_draft(brief, best, "Apply the audience’s clearest suggestion.", source)
            if stopped():
                break
            test = as_test(audience.react(panel, candidate))
        except Exception as exc:
            log.info("Audience rewrite skipped for %s: %s", idea["id"], plain(exc))
            break
        kept = test["score"] > best_test["score"]
        if on_attempt and not stopped():
            on_attempt(candidate, kept)
        if not kept:
            break
        best = {**best, **candidate, "script_test": test}
        best_test, rewrite = test, candidate
    result = {**best_test, "review": {"passes": attempts, "improved": rewrite is not None}}
    return rewrite, result


def render_one(iid: str) -> dict[str, Any] | None:
    """Render an idea that start_render already marked running and return that version."""
    idea = db.get_idea(iid)
    assert idea
    running = idea["render"] or {}
    duration = running.get("duration", render.DEFAULT_DURATION)
    phase_lock = threading.Lock()
    active = True

    def save_phase(phase: render.RenderPhase) -> None:
        with phase_lock:
            if active and running.get("phase") != phase:
                db.update_idea(iid, render={**running, "phase": phase})
                running["phase"] = phase

    try:
        url = render.render(render.prompt_for(idea, duration), duration, on_phase=save_phase)
    except Exception as e:
        log.warning("render failed for idea %s: %s", iid, e)
        result = {"status": "failed", "video_url": None, "error": plain(e), "duration": duration}
    else:
        result = {"status": "done", "video_url": url, "error": None, "duration": duration}
    finally:
        with phase_lock:
            active = False
    db.update_idea(iid, render=result)
    return {**idea, "render": result} if result["status"] == "done" else None


def test_videos(brief: str, iids: list[str], threshold: int) -> int:
    """Video-test the given rendered ideas with one panel. Returns how many were tested."""
    panel = audience.personas(brief)

    def one(iid: str) -> bool:
        try:
            db.save_estimate(iid, video_test(panel, db.get_idea(iid)), threshold)  # type: ignore[arg-type]
            return True
        except Exception as e:
            log.warning("video test failed for idea %s: %s", iid, e)
            return False

    with ThreadPoolExecutor(4) as pool:
        return sum(pool.map(one, iids))


_draft_jobs: dict[str, tuple[threading.Event, str]] = {}
_jobs_lock = threading.RLock()


def start_job(pid: str, mid: str, work: Callable[[threading.Event], None], *, brief_id: str | None = None) -> bool:
    with _jobs_lock:
        if pid in _draft_jobs or not db.start_batch(pid, brief_id):
            return False
        cancelled = threading.Event()
        _draft_jobs[pid] = (cancelled, mid)

    def run() -> None:
        try:
            work(cancelled)
        finally:
            with _jobs_lock:
                if _draft_jobs.get(pid) == (cancelled, mid):
                    _draft_jobs.pop(pid, None)

    threading.Thread(target=run, name=f"drafts:{pid}", daemon=True).start()
    return True


def request_stop(pid: str) -> bool:
    with _jobs_lock:
        job = _draft_jobs.get(pid)
        if job is None or (db.get_project(pid) or {}).get("stage") not in ("ideas", "script_test"):
            return False
        event, mid = job
        event.set()
        _draft_jobs.pop(pid)
        steps = [step for step in (db.get_message(mid) or {}).get("steps", []) if step["done"]]
        db.update_message(mid, text="Stopped. Any saved work is on the canvas.", steps=steps)
        db.update_project(pid, stage=None, error=None)
        return True


def run_batch(pid: str, mid: str, draft_count: int | None = None, drafts_only: bool = False, cancelled: threading.Event | None = None, approved_brief: str = "") -> None:
    """The whole loop for one project. db.start_batch already set stage "ideas". Never raises: a failure ends the
    batch with project.error set and the message saying why."""
    steps = Steps(mid, cancelled)
    problems: list[str] = []
    stopped = cancelled.is_set if cancelled is not None else lambda: False

    try:
        project = db.get_project(pid)
        brand = db.get_brand(project["brand_id"])  # type: ignore[index]
        assert project and brand
        rules, brief = project["rules"], campaign_brief(brand, project)
        if approved_brief:
            brief += f"\n\nApproved brief for these drafts:\n{approved_brief}"
        n = draft_count or rules["ideas_per_batch"]

        # 1. ideas
        source = {"brand+wild": f"from {brand['name']}'s site and random words",
                  "brand": f"from {brand['name']}'s site", "wild": "from random words"}[rules["seeds"]]
        if rules["seeds"] != "wild" and not brand["words"]:
            source = "from random words (no site words for this brand)"
        steps.run(f"Writing {n} ideas {source}")
        writing_step = steps.steps[-1]
        draft_map = DraftMap()
        writing_step["draft_map"] = []
        steps.save()
        drafts = []
        point_ids: list[int | None] = []
        try:
            if not stopped():
                for idea in write_ideas(brief, brand["words"], db.idea_memory(brand["id"]), n, rules["seeds"], True):
                    if stopped():
                        break
                    drafts.append(idea)
                    vector = idea.pop("_embedding", None)
                    point_ids.append(draft_map.add(idea, vector) if vector is not None else None)
                    writing_step["draft_map"] = draft_map.project()
                    steps.save()
        finally:
            with _jobs_lock:
                ideas = [] if stopped() else db.add_ideas(pid, drafts, batch_id=mid)
        if stopped():
            return
        if not ideas:
            raise RuntimeError("No ideas got past the quality check. Run the batch again, or widen the brief.")
        writing_step["draft_map"] = draft_map.project(freeze=True)
        steps.done(f"Wrote {len(ideas)} ideas {source}" if len(ideas) == n
                   else f"Wrote {len(ideas)} of {n} ideas {source} (the rest were too close to earlier ones)")

        # 2. script test
        with _jobs_lock:
            if stopped():
                return
            db.update_project(pid, stage="script_test")
        steps.run(f"Testing {len(ideas)} drafts with the audience")
        failed: list[Exception] = []
        panel = audience.personas(brief) if approved_brief and not stopped() else None
        originals = {idea["id"]: idea for idea in ideas}
        points_by_idea = dict(zip(originals, point_ids))
        for iid, result in audience.score_all(brief, ideas, stopped, panel=panel):
            if stopped():
                break
            if isinstance(result, Exception):
                failed.append(result)
            else:
                test = as_test(result)
                parent = points_by_idea[iid]

                def record_attempt(candidate: dict, kept: bool) -> None:
                    nonlocal parent
                    if parent is None:
                        return
                    try:
                        point = draft_map.attempt(parent, candidate, kept)
                        writing_step["draft_map"] = draft_map.project()
                        steps.save()
                        if kept:
                            parent = point
                    except Exception:
                        log.exception("Couldn't plot audience rewrite")

                if panel:
                    original = {**originals[iid], "script_test":test}
                    rewrite, reviewed = audience_review(brief, original, test, panel, rules["render_above"],
                                                        steps, stopped, record_attempt)
                    with _jobs_lock:
                        if stopped():
                            return
                        if not rewrite or not db.save_revision(original, rewrite, reviewed, decision=None):
                            db.update_idea(iid, script_test=reviewed)
                    steps.substep("")
                else:
                    with _jobs_lock:
                        if stopped():
                            return
                        db.update_idea(iid, script_test=test)
        if stopped():
            return
        if len(failed) == len(ideas):
            raise RuntimeError(f"The audience test failed: {plain(failed[0])}")
        if failed:
            problems.append(f"Couldn't test {len(failed)} of {len(ideas)} drafts ({plain(failed[0])}).")
        scored = sorted((i for i in db.list_ideas(pid) if i["id"] in {x["id"] for x in ideas} and i["script_test"]),
                        key=lambda i: -i["script_test"]["score"])
        passed = [i for i in scored if i["script_test"]["score"] >= rules["render_above"]]
        if drafts_only:
            report = None
            if approved_brief and scored:
                reactions = [reaction for idea in scored for reaction in idea["script_test"]["reactions"]]
                passes = sum(idea["script_test"].get("review", {}).get("passes", 0) for idea in scored)
                report = {
                    "source": "simulated", "score": scored[0]["script_test"]["score"],
                    "reactions": [reaction for verdict in ("stops", "other") if (reaction := next(
                        (entry for entry in reactions if (entry["verdict"] == "stops") == (verdict == "stops")), None
                    ))],
                    "review": {"passes":passes, "improved":any(idea["script_test"].get("review", {}).get("improved") for idea in scored)},
                }
            steps.done(f"{len(scored)} tested drafts available to select and render", report=report)
            return
        steps.done(f"{len(passed)} of {len(scored)} passed the audience test")

        if stopped():
            return

        # 3. render the strongest
        top = passed[:rules["max_renders"]]
        if not passed:
            steps.done("No drafts were selected for rendering")
            return
        if not top:
            steps.done("Rendering is off (max 0 renders per batch)")
            return
        key("FAL_KEY")
        with _jobs_lock:
            if stopped():
                return
            db.update_project(pid, stage="rendering")
        started = [i["id"] for i in top if db.start_render(i["id"], duration=rules["video_duration"])]
        if not started:
            steps.done("No drafts were available to render")
            return
        steps.run(f"Rendering the {len(started)} strongest with fal")
        with ThreadPoolExecutor(max(1, len(started))) as pool:
            ok = [iid for iid, worked in zip(started, pool.map(render_one, started)) if worked]
        if not ok:
            raise RuntimeError(f"Every render failed: {db.get_idea(started[0])['render']['error']}")  # type: ignore[index]
        steps.done(f"Rendered {len(ok)} with fal" if len(ok) == len(started)
                   else f"Rendered {len(ok)} of {len(started)} with fal")
        if len(ok) < len(started):
            problems.append(f"{len(started) - len(ok)} render(s) failed. Open the idea to render it again.")

        # 4. video test
        if rules["test_videos"]:
            db.update_project(pid, stage="video_test")
            steps.run(f"Testing the {len(ok)} concepts with the audience")
            tested = test_videos(brief, ok, rules["post_above"])
            ready = sum(1 for iid in ok if ((db.get_idea(iid) or {}).get("video_test") or {}).get("score", -1)
                        >= rules["post_above"])
            steps.done(f"Tested {tested} video{"s" if tested != 1 else ""}: {ready} ready to post")
            if tested < len(ok):
                problems.append(f"Couldn't test {len(ok) - tested} of {len(ok)} videos.")
    except Exception as e:
        with _jobs_lock:
            if not stopped():
                log.exception("batch failed for project %s", pid)
                steps.stop(plain(e))
                problems.insert(0, plain(e))
    finally:
        with _jobs_lock:
            if not stopped():
                db.update_project(pid, stage=None, error=" ".join(problems) or None)


def start(pid: str, mid: str, *, draft_count: int | None = None, drafts_only: bool = False, approved_brief: str = "", brief_id: str | None = None) -> bool:
    """Start a batch in the background, its steps going into message mid. False if one is already running."""
    require_text_provider()   # fail fast, before the stage changes
    return start_job(pid, mid, lambda cancelled: run_batch(pid, mid, draft_count, drafts_only, cancelled, approved_brief),
                     brief_id=brief_id)


def render_and_test(iid: str) -> None:
    """A manual render (POST /ideas/{id}/render), then its video test if the project's rules say so."""
    idea = db.get_idea(iid)
    project = db.get_project(idea["project_id"])  # type: ignore[index]
    assert idea and project
    rendered = render_one(iid)
    if not rendered:
        return
    if project["rules"]["test_videos"]:
        brand = db.get_brand(project["brand_id"])
        try:
            panel = audience.personas(campaign_brief(brand, project))
            estimate = video_test(panel, rendered)
            db.save_estimate(iid, estimate, project["rules"]["post_above"], video_url=rendered["render"]["video_url"])
        except Exception:
            log.exception("Optional retention estimate failed for rendered idea %s", iid)


# ------------------------------------------------------------------ weekly

def weekly_tick(now: datetime | None = None) -> list[str]:
    """Start every weekly batch that is due and move its next_batch_at on a week. Returns the projects started."""
    now = (now or datetime.now()).astimezone()
    started = []
    for project in db.list_projects():
        due = project["next_batch_at"]
        if not project["rules"]["weekly"] or not due or datetime.fromisoformat(due) > now:
            continue
        db.update_project(project["id"], next_batch_at=next_monday_9(now).isoformat())
        if project["stage"] is None:
            message = db.add_message(project["id"], "assistant", "It’s Monday at 9:00. I’m generating and testing this week’s drafts.")
            try:
                if start(project["id"], message["id"], drafts_only=True):
                    started.append(project["id"])
            except Exception as e:
                db.update_project(project["id"], error=f"The weekly batch couldn't start: {plain(e)}")
    return started


def weekly_loop(every: float = 60) -> None:
    def loop() -> None:
        while True:
            try:
                weekly_tick()
            except Exception:
                log.exception("weekly tick failed")
            time.sleep(every)
    threading.Thread(target=loop, name="weekly", daemon=True).start()


def refine_selection(pid: str, mid: str, ideas: list[dict], instruction: str, cancelled: threading.Event) -> None:
    steps = Steps(mid, cancelled)
    revised = 0
    try:
        for index, idea in enumerate(ideas, start=1):
            if cancelled.is_set():
                break
            steps.run(f"Refining draft {index} of {len(ideas)}")
            try:
                if not improve(idea, instruction, cancelled=cancelled):
                    raise ValueError("The draft changed before it could be saved.")
            except Exception as exc:
                log.warning("Draft %s could not be refined: %s", idea["id"], plain(exc))
                steps.done(f"Draft {index} kept its previous version")
            else:
                revised += 1
                steps.done(f"Draft {index} revised and audience tested")
        with _jobs_lock:
            if not cancelled.is_set():
                db.update_message(mid, text=f"Refined and tested {revised} of {len(ideas)} selected drafts.")
    finally:
        with _jobs_lock:
            if not cancelled.is_set():
                db.update_project(pid, stage=None)



def retest_drafts(ideas: list[dict], mid: str, cancelled: threading.Event) -> None:
    pid = ideas[0]["project_id"]
    steps = Steps(mid, cancelled)
    try:
        with _jobs_lock:
            if cancelled.is_set():
                return
            db.update_project(pid, stage="script_test")
            steps.run("Retesting selected drafts with the audience")
        project = db.get_project(pid)
        brief = campaign_brief(db.get_brand(project["brand_id"]), project)
        panel = audience.personas(brief)
        reports = []
        for index, idea in enumerate(ideas, start=1):
            if cancelled.is_set():
                return
            steps.substep(f"Testing draft {index} of {len(ideas)}")
            try:
                report = as_test(audience.react(panel, idea))
            except Exception as exc:
                log.info("Audience retest failed for %s: %s", idea["id"], plain(exc))
                continue
            with _jobs_lock:
                if cancelled.is_set():
                    return
                current = db.get_idea(idea["id"])
                if (not current or len(current.get("revisions") or []) != len(idea.get("revisions") or [])
                        or any(current[field] != idea[field] for field in ("hook", "concept", "caption"))):
                    continue
                review = (idea.get("script_test") or {}).get("review")
                if review:
                    report["review"] = review
                db.update_idea(idea["id"], script_test=report)
                reports.append(report)
        with _jobs_lock:
            if not cancelled.is_set():
                if len(ideas) == 1 and reports:
                    steps.done("Audience retest complete", report=reports[0])
                else:
                    steps.done(f"{len(reports)} of {len(ideas)} selected drafts retested")
                if len(reports) < len(ideas):
                    db.update_message(mid, text="Some audience tests couldn’t finish. You can retry those drafts.")
    except Exception as exc:
        log.info("Audience retest failed in %s: %s", pid, plain(exc))
        with _jobs_lock:
            if not cancelled.is_set():
                db.update_message(mid, text="The audience retest couldn’t finish. You can try again.", steps=[])
    finally:
        with _jobs_lock:
            if not cancelled.is_set():
                db.update_project(pid, stage=None)

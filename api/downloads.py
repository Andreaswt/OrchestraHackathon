"""Package saved video versions as a ZIP for the canvas selection."""
from __future__ import annotations

import re
from pathlib import Path
from tempfile import SpooledTemporaryFile
from urllib.parse import urlsplit
from zipfile import ZIP_STORED, ZipFile

import httpx

import db

LOCAL_RENDER_DIR = Path(__file__).resolve().parents[1] / "web" / "public" / "local-renders"
LOCAL_RENDER_URL = re.compile(r"/local-renders/([a-z0-9-]+\.mp4)")


class DownloadError(ValueError):
    pass


def entries(versions: dict[str, int]) -> list[tuple[str, str | Path]]:
    clips = []
    for idea_id, number in versions.items():
        idea = db.get_idea(idea_id)
        if not idea:
            raise DownloadError("A selected video is no longer available.")
        revisions = idea.get("revisions") or [db.version(idea)]
        if not 1 <= number <= len(revisions):
            raise DownloadError("A selected video version is no longer available.")
        revision = revisions[number - 1]
        url = revision.get("url")
        if not url:
            raise DownloadError("A selected video has no finished render.")
        if match := LOCAL_RENDER_URL.fullmatch(url):
            source = LOCAL_RENDER_DIR / match[1]
            if not source.is_file():
                raise DownloadError("A selected video’s file is unavailable.")
        else:
            parsed = urlsplit(url)
            host = parsed.hostname or ""
            if (parsed.scheme != "https" or parsed.username is not None or parsed.port not in (None, 443)
                    or not (host == "fal.media" or host.endswith(".fal.media"))):
                raise DownloadError("A selected video’s file is unavailable.")
            source = url
        title = re.sub(r"[^a-zA-Z0-9]+", "-", revision["hook"]).strip("-")[:64] or "reel"
        clips.append((f"{title}-v{number}-{idea['id']}.mp4", source))
    return clips


def archive(clips: list[tuple[str, str | Path]]) -> SpooledTemporaryFile:
    output = SpooledTemporaryFile(max_size=8 * 1024 * 1024)
    try:
        with httpx.Client(timeout=30, follow_redirects=False) as client, ZipFile(output, "w", ZIP_STORED) as bundle:
            for name, source in clips:
                if isinstance(source, Path):
                    bundle.write(source, name)
                    continue
                with client.stream("GET", source) as video:
                    video.raise_for_status()
                    with bundle.open(name, "w") as destination:
                        for chunk in video.iter_bytes():
                            destination.write(chunk)
        output.seek(0)
        return output
    except BaseException:
        output.close()
        raise

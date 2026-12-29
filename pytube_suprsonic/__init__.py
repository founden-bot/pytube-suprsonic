"""pytube's and pytubefix's `YouTube`, `Playlist` and `Channel`, with the files coming through Suprsonic (https://suprsonic.ai).

YouTube refuses most cloud servers ("Sign in to confirm you're not a bot"), and it has no files with both picture and
sound any more, so `yt.streams.get_highest_resolution()` finds nothing or needs FFmpeg. Here the same calls give one MP4
with both. The file is fetched by Suprsonic's API, which charges only for one that arrives.

The key is read from SUPRSONIC_API_KEY. Where YouTube lets your machine in, `YouTube.first = pytube.YouTube` has pytube
asked first, for free.
"""

from __future__ import annotations

import http.client
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Iterator, Sequence
from datetime import datetime
from functools import cached_property
from pathlib import Path
from typing import Any, BinaryIO
from urllib.parse import parse_qs, urlparse

from . import exceptions
from .exceptions import NoKey, NotReady, PytubeError, RegexMatchError, Unreachable, VideoUnavailable

__version__ = "0.1.3"
__all__ = ["Channel", "Playlist", "Stream", "StreamQuery", "YouTube", "exceptions"]

API = "https://suprsonic.ai/v1/video"
KEY_PAGE = "https://suprsonic.ai/get-api-key?utm_source=pytube&utm_medium=package"
CREDITS = {"mp4": 3, "m4a": 2}
LONGEST_WAIT = 20 * 60  # seconds one ask waits for a file to be made; a later ask goes on with the same one
CHUNK = 1024 * 1024


# The API


def _saved_key() -> str:
    try:
        root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        return (root / "suprsonic" / "key").read_text(encoding="utf-8").strip()
    except (OSError, ValueError, RuntimeError):
        return ""


def _ask(path: str, body: dict[str, Any], video: str) -> dict[str, Any]:
    """One answer of the API. A long video is asked for again until its file is ready: asking is free, and asking again
    for the same file never starts or charges a second one."""
    key = (os.environ.get("SUPRSONIC_API_KEY") or _saved_key()).strip()
    if not key:
        raise NoKey(
            f"pytube-suprsonic needs a key: run `uvx suprsonic login` (saves ~/.config/suprsonic/key) or set "
            f"SUPRSONIC_API_KEY from {KEY_PAGE} "
            f"(25 free credits, {CREDITS['mp4']} a video, {CREDITS['m4a']} its sound)"
        )
    until, failures = time.monotonic() + LONGEST_WAIT, 0
    while True:
        request = urllib.request.Request(
            f"{API}/{path}",
            data=json.dumps(body).encode(),
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "User-Agent": f"pytube-suprsonic/{__version__}",
            },
        )
        try:
            try:
                with urllib.request.urlopen(request, timeout=300) as response:
                    answer = json.load(response)
            except urllib.error.HTTPError as error:  # a refusal, with its reason in the same shape
                with error:
                    answer = json.load(error)
        except (OSError, ValueError, http.client.HTTPException) as error:
            failures += 1
            if failures > 3:
                raise Unreachable("Suprsonic could not be reached") from error
            time.sleep(2 * failures)
            continue
        data, error = answer.get("data") or {}, answer.get("error") or {}
        if answer.get("success") and data.get("status") != "processing":
            return {**data, "credits": answer.get("credits_used") or 0}
        if answer.get("success"):
            pause = data.get("retry_after_seconds") or 20
            body = {"job_id": data["job_id"]} if data.get("job_id") else body
        elif error.get("status") == 429:
            pause = error.get("retry_after_seconds") or 60
        else:
            raise VideoUnavailable(video, _reason(error), error.get("status"), error.get("payment_url"))
        if time.monotonic() + pause > until:
            raise NotReady(
                "Suprsonic did not have the file ready in time. Ask for the same video again: it is kept for you, and charged once"
            )
        time.sleep(pause)


def _reason(error: dict[str, Any]) -> str:
    said = " ".join(str(error.get("detail") or error.get("title") or "it gave no reason").split())
    pay = error.get("payment_url")
    if pay:
        return said if pay in said else f"{said} {pay}"
    if error.get("status") in (401, 403):
        return f"Suprsonic refused the API key: {said}"
    return f"Suprsonic could not deliver it, so nothing was charged: {said}"


def _bytes_of(link: str, timeout: float | None) -> Iterator[tuple[bytes, int]]:
    """The file's pieces, each with the size of the whole, asked for again from where they stopped when the connection
    breaks."""
    at, size, breaks = 0, 0, 0
    while True:
        try:
            request = urllib.request.Request(link, headers={"Range": f"bytes={at}-"} if at else {})
            with urllib.request.urlopen(request, timeout=timeout or 60) as response:
                size = size or int(response.headers.get("Content-Length") or 0)
                while chunk := response.read(CHUNK):
                    at, breaks = at + len(chunk), 0
                    yield chunk, max(size, at)
            if at >= size:
                return
            raise ConnectionError(f"the file stopped at {at} of {size} bytes")
        except (OSError, http.client.HTTPException) as error:
            breaks += 1
            if breaks > 5:
                raise Unreachable("The file could not be read to its end. Asked for again within an hour, it is free") from error
            time.sleep(breaks)


# The files that can be chosen


def safe_filename(s: str, max_length: int = 255) -> str:
    """A title as a file name, without what file systems refuse."""
    return re.sub(r'[\x00-\x1f"#$%\'*,./:;<>?\\^|~]', "", s)[:max_length].rstrip() or "video"


class Stream:
    """One file of a video. Its numbers are YouTube's own (18, 22, 37 for picture and sound, 140 for the sound), so code
    that asks for them finds them. The file is made, and charged, when it is first needed."""

    is_dash = is_otf = is_sabr = is_3d = is_hdr = is_live = False
    fps = bitrate = None

    def __init__(self, video: YouTube, itag: int, height: int | None, both: bool):
        self._video, self._height = video, height
        self.itag = itag
        self.resolution = f"{height}p" if height else None
        self.abr = "128kbps" if both or not height else None
        self.type, self.subtype = ("video" if height else "audio"), "mp4"
        self.mime_type = f"{self.type}/{self.subtype}"
        self.video_codec = "avc1.640028" if height else None
        self.audio_codec = "mp4a.40.2" if self.abr else None
        self.codecs = [c for c in (self.video_codec, self.audio_codec) if c]
        self.is_progressive, self.is_adaptive = both, not both
        self._size = 0

    def __repr__(self) -> str:
        shown = {"itag": self.itag, "mime_type": self.mime_type, "res": self.resolution, "abr": self.abr}
        said = " ".join(f'{k}="{v}"' for k, v in shown.items() if v)
        return f'<Stream: {said} progressive="{self.is_progressive}">'

    @property
    def includes_audio_track(self) -> bool:
        return self.audio_codec is not None

    @property
    def includes_video_track(self) -> bool:
        return self.video_codec is not None

    @cached_property
    def _delivered(self) -> dict[str, Any]:
        file = {"format": "mp4", "quality": str(self._height)} if self._height else {"format": "m4a"}
        data = _ask("download", {"url": self._video.watch_url, **file}, self._video.name)
        self._video._told.update({k: data[k] for k in ("title", "duration_seconds", "thumbnail_url") if data.get(k)})
        return data

    @property
    def url(self) -> str:
        """Where the finished file is, for one hour."""
        return self._delivered["download_url"]

    @property
    def expiration(self) -> datetime:
        return datetime.fromisoformat(self._delivered["expires_at"].replace("Z", "+00:00"))

    @property
    def filesize(self) -> int:
        if not self._size:
            with urllib.request.urlopen(urllib.request.Request(self.url, headers={"Range": "bytes=0-0"}), timeout=60) as response:
                self._size = int(response.headers["Content-Range"].rpartition("/")[2])
        return self._size

    filesize_approx = property(lambda self: self.filesize)
    filesize_kb = property(lambda self: round(self.filesize / 1024, 3))
    filesize_mb = property(lambda self: round(self.filesize / 1024**2, 3))
    filesize_gb = property(lambda self: round(self.filesize / 1024**3, 3))
    credits = property(lambda self: self._delivered["credits"], doc="What the file cost: 0 when it was asked for within the hour.")

    @property
    def title(self) -> str:
        return self._video.title

    @property
    def default_filename(self) -> str:
        return f"{safe_filename(self.title)}.{'mp4' if self._height else 'm4a'}"

    def get_file_path(self, filename: str | None = None, output_path: str | None = None, filename_prefix: str | None = None, **_: Any) -> str:
        folder = os.path.abspath(output_path or os.getcwd())
        os.makedirs(folder, exist_ok=True)
        return os.path.join(folder, f"{filename_prefix or ''}{filename or self.default_filename}")

    def exists_at_path(self, file_path: str) -> bool:
        return os.path.isfile(file_path) and os.path.getsize(file_path) > 0

    def download(
        self,
        output_path: str | None = None,
        filename: str | None = None,
        filename_prefix: str | None = None,
        skip_existing: bool = True,
        timeout: float | None = None,
        max_retries: int = 0,
        **_: Any,
    ) -> str:
        """Saves the file and answers with its path. A file that is there already is kept and costs nothing."""
        where = {"filename": filename, "output_path": output_path, "filename_prefix": filename_prefix}
        # A name of its own is known before the file is made; the video's title comes with it.
        if filename and skip_existing and self.exists_at_path(there := self.get_file_path(**where)):
            return self.on_complete(there)
        if free := self._free_download(where, skip_existing, timeout, max_retries):
            return self.on_complete(free)
        self._delivered  # the title is known from here
        path = self.get_file_path(**where)
        if not (skip_existing and self.exists_at_path(path)):
            with open(f"{path}.part", "wb") as file:
                self._write(file, timeout)
            os.replace(f"{path}.part", path)
        return self.on_complete(path)

    def _free_download(self, where: dict[str, str | None], skip_existing: bool, timeout: float | None, max_retries: int) -> str | None:
        """The same file from pytube or pytubefix, when `YouTube.first` names one and YouTube lets it. It is made in a
        folder of its own, so a download that breaks off leaves nothing behind."""
        folder = os.path.abspath(where["output_path"] or os.getcwd())
        os.makedirs(folder, exist_ok=True)
        try:
            theirs = self._video._theirs
            if not theirs:
                return None
            if not self._height:
                stream = theirs.streams.get_audio_only()
            elif self.is_progressive:
                stream = theirs.streams.get_by_resolution(self.resolution)
            else:
                stream = theirs.streams.filter(only_video=True, subtype="mp4", resolution=self.resolution).first()
            if not stream or (self.is_progressive and not getattr(stream, "includes_audio_track", True)):
                return None
            with tempfile.TemporaryDirectory(dir=folder) as own:
                name = {"filename": where["filename"], "filename_prefix": where["filename_prefix"]}
                made = stream.download(output_path=own, **name, timeout=timeout, max_retries=max_retries)
                path = os.path.join(folder, os.path.basename(made))
                if not (skip_existing and self.exists_at_path(path)):
                    os.replace(made, path)
            return path
        except Exception:  # refused, blocked or broken: whichever it is, the file comes through Suprsonic
            return None

    def _write(self, file: BinaryIO, timeout: float | None = None) -> None:
        for chunk, left in self._pieces(timeout):
            self.on_progress(chunk, file, left)

    def _pieces(self, timeout: float | None = None) -> Iterator[tuple[bytes, int]]:
        got = 0
        for chunk, self._size in _bytes_of(self.url, timeout):
            got += len(chunk)
            yield chunk, self._size - got

    def stream_to_buffer(self, buffer: BinaryIO) -> None:
        self._write(buffer)
        self.on_complete(None)

    def iter_chunks(self, chunk_size: int | None = None) -> Iterator[bytes]:
        return (chunk for chunk, _ in self._pieces())

    def on_progress(self, chunk: bytes, file_handler: BinaryIO, bytes_remaining: int) -> None:
        file_handler.write(chunk)
        if self._video._on_progress:
            self._video._on_progress(self, chunk, bytes_remaining)

    def on_complete(self, file_path: Any) -> Any:
        if self._video._on_complete:
            self._video._on_complete(self, file_path)
        return file_path


class StreamQuery(Sequence[Stream]):
    """The files of a video, chosen by pytube's own calls."""

    def __init__(self, fmt_streams: Iterable[Stream]):
        self.fmt_streams = list(fmt_streams)

    def filter(
        self,
        *,
        res: str | None = None,
        resolution: str | None = None,
        only_audio: bool | None = None,
        only_video: bool | None = None,
        progressive: bool | None = None,
        adaptive: bool | None = None,
        file_extension: str | None = None,
        custom_filter_functions: Iterable[Callable[[Stream], bool]] | None = None,
        **same: Any,
    ) -> StreamQuery:
        same = {**same, "resolution": res or resolution, "subtype": file_extension or same.get("subtype")}
        tests: list[Callable[[Stream], Any]] = [lambda s, k=k, v=v: getattr(s, k, None) == v for k, v in same.items() if v is not None]
        if only_audio:
            tests.append(lambda s: s.includes_audio_track and not s.includes_video_track)
        if only_video:
            tests.append(lambda s: s.includes_video_track and not s.includes_audio_track)
        if progressive:
            tests.append(lambda s: s.is_progressive)
        if adaptive:
            tests.append(lambda s: s.is_adaptive)
        tests.extend(custom_filter_functions or [])
        return StreamQuery(s for s in self.fmt_streams if all(test(s) for test in tests))

    def order_by(self, attribute_name: str) -> StreamQuery:
        having = [s for s in self.fmt_streams if getattr(s, attribute_name, None) is not None]

        def rank(stream: Stream) -> tuple[int, str]:
            value = str(getattr(stream, attribute_name))
            number = re.search(r"\d+", value)
            return (int(number.group()) if number else 0, value)

        return StreamQuery(sorted(having, key=rank))

    def desc(self) -> StreamQuery:
        return StreamQuery(reversed(self.fmt_streams))

    def asc(self) -> StreamQuery:
        return self

    def otf(self, is_otf: bool = False) -> StreamQuery:
        return StreamQuery([] if is_otf else self.fmt_streams)

    def get_by_itag(self, itag: int) -> Stream | None:
        return next((s for s in self.fmt_streams if s.itag == int(itag)), None)

    def get_by_resolution(self, resolution: str) -> Stream | None:
        return self.filter(progressive=True, resolution=resolution).first()

    def get_highest_resolution(self, progressive: bool = True, mime_type: str | None = None) -> Stream | None:
        return self.filter(type="video", progressive=progressive, mime_type=mime_type).order_by("resolution").last()

    def get_lowest_resolution(self, progressive: bool = True) -> Stream | None:
        return self.filter(type="video", progressive=progressive).order_by("resolution").first()

    def get_audio_only(self, subtype: str = "mp4") -> Stream | None:
        return self.filter(only_audio=True, subtype=subtype).last()

    def first(self) -> Stream | None:
        return self.fmt_streams[0] if self.fmt_streams else None

    def last(self) -> Stream | None:
        return self.fmt_streams[-1] if self.fmt_streams else None

    def all(self) -> list[Stream]:
        return self.fmt_streams

    def __getitem__(self, i: Any) -> Any:
        return self.fmt_streams[i]

    def __len__(self) -> int:
        return len(self.fmt_streams)

    def __repr__(self) -> str:
        return f"{self.fmt_streams}"


# The video


def _video_id(url: str) -> str | None:
    """The id in a YouTube link, or None for a link to another site. A text that is neither is refused, as pytube does."""
    text = str(url).strip()
    host = (urlparse(text).hostname or "").removeprefix("www.")
    if host and not re.search(r"(^|\.)(youtube\.com|youtube-nocookie\.com|youtu\.be)$", host):
        return None
    if match := re.search(r"(?:v=|/)([0-9A-Za-z_-]{11})(?![0-9A-Za-z_-])", text):
        return match.group(1)
    raise RegexMatchError(caller="video_id", pattern=r"(?:v=|\/)([0-9A-Za-z_-]{11}).*")


class YouTube:
    """A video by its link. Public links of TikTok, Instagram, Facebook, X and Vimeo work too."""

    #: pytube's or pytubefix's own `YouTube`, asked first where YouTube lets your machine in. What it gets is free.
    first: Any = None

    def __init__(self, url: str, *args: Any, on_progress_callback: Any = None, on_complete_callback: Any = None, **_: Any):
        # pytube takes the two callbacks after the link, pytubefix the name of a client before them.
        calls = [a for a in args if callable(a)]
        self._on_progress = on_progress_callback or (calls[0] if calls else None)
        self._on_complete = on_complete_callback or (calls[1] if len(calls) > 1 else None)
        self.video_id = _video_id(url)
        self.watch_url = f"https://www.youtube.com/watch?v={self.video_id}" if self.video_id else str(url).strip()
        self.embed_url = f"https://www.youtube.com/embed/{self.video_id}" if self.video_id else self.watch_url
        self.name = self.video_id or self.watch_url
        self._told: dict[str, Any] = {}

    @classmethod
    def from_id(cls, video_id: str) -> YouTube:
        return cls(f"https://www.youtube.com/watch?v={video_id}")

    def __repr__(self) -> str:
        return f"<pytube_suprsonic.YouTube object: videoId={self.name}>"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, YouTube) and self.watch_url == other.watch_url

    def __hash__(self) -> int:
        return hash(self.watch_url)

    @cached_property
    def _theirs(self) -> Any:
        first = type(self).first
        if not (first and self.video_id):
            return None
        return first(self.watch_url, on_progress_callback=self._on_progress)

    @cached_property
    def streams(self) -> StreamQuery:
        """The files on offer, best first: picture and sound together, picture by itself, sound by itself. A video that is
        smaller than the size you choose comes at the size it has."""
        sizes = [(1080, 37, 137), (720, 22, 136), (480, 59, 135), (360, 18, 134)]
        return StreamQuery(
            [Stream(self, both, height, True) for height, both, _ in sizes]
            + [Stream(self, alone, height, False) for height, _, alone in sizes]
            + [Stream(self, 140, None, False)]
        )

    fmt_streams = property(lambda self: self.streams.fmt_streams)

    def _detail(self, theirs: str, ours: str) -> Any:
        """What is known of the video: from pytube where it is asked first, from the file's own answer, or for 1 credit."""
        if ours in self._told:
            return self._told[ours]
        try:
            if self._theirs and (value := getattr(self._theirs, theirs)):
                self._told[ours] = value
                return value
        except Exception:
            pass
        if "info" not in self._told:
            self._told = {**_ask("info", {"url": self.watch_url}, self.name), **self._told, "info": True}
        return self._told.get(ours)

    @property
    def title(self) -> str:
        return self._detail("title", "title") or self.name

    @property
    def length(self) -> int:
        return round(self._detail("length", "duration_seconds") or 0)

    @property
    def author(self) -> str:
        return self._detail("author", "uploader") or "unknown"

    @property
    def views(self) -> int:
        return int(self._detail("views", "view_count") or 0)

    @property
    def thumbnail_url(self) -> str:
        return self._detail("thumbnail_url", "thumbnail_url") or f"https://img.youtube.com/vi/{self.video_id}/hqdefault.jpg"

    @property
    def publish_date(self) -> datetime | None:
        value = self._detail("publish_date", "upload_date")
        return datetime.fromisoformat(value) if isinstance(value, str) else value

    def check_availability(self) -> None:
        """Raises VideoUnavailable when the video cannot be read."""
        self._detail("title", "title")

    def register_on_progress_callback(self, func: Callable[[Any, bytes, int], None]) -> None:
        self._on_progress = func

    def register_on_complete_callback(self, func: Callable[[Any, str | None], None]) -> None:
        self._on_complete = func


class Playlist(Sequence[str]):
    """The videos of a playlist, up to its first 200: the whole list is 1 credit."""

    def __init__(self, url: str, *_: Any, **__: Any):
        listed = parse_qs(urlparse(url).query).get("list")
        self.playlist_id = listed[0] if listed else None
        self.playlist_url = f"https://www.youtube.com/playlist?list={self.playlist_id}" if self.playlist_id else url

    @cached_property
    def _data(self) -> dict[str, Any]:
        return _ask("info", {"url": self.playlist_url, "max_videos": 200}, self.playlist_url)

    title = property(lambda self: self._data.get("title"))
    owner = property(lambda self: self._data.get("uploader"))
    video_urls = property(lambda self: [v["url"] for v in self._data.get("videos") or []])
    length = property(lambda self: len(self))

    @property
    def videos(self) -> list[YouTube]:
        """Each video with what the list says of it, so its title costs nothing more."""
        found = []
        for told in self._data.get("videos") or []:
            video = YouTube(told["url"])
            video._told = {k: v for k, v in told.items() if v is not None}
            found.append(video)
        return found

    def __getitem__(self, i: Any) -> Any:
        return self.video_urls[i]

    def __len__(self) -> int:
        return len(self.video_urls)

    def __repr__(self) -> str:
        return f"{self.video_urls}"


class Channel(Playlist):
    """The newest videos of a channel, up to 200."""

    channel_name = property(lambda self: self._data.get("uploader") or self._data.get("title"))

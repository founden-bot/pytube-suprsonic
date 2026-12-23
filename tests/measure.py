"""What Python's YouTube libraries bring home from this machine: eight public videos, the first 200 KB of each file.
Run by hand on cloud servers (.github/workflows/measure.yml). Without a Suprsonic key the last row is left out."""

import json
import os
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
VIDEOS = ["jNQXAC9IVRw", "aqz-KE-bpKQ", "dQw4w9WgXcQ", "k5Z7sFwFF7Q", "UF8uR6Z6KLc", "arj7oStGLkU", "YE7VzlLtp-4", "LXb3EKWsInQ"]


class Enough(Exception):
    pass


class Begins:
    """A file that has seen enough after 200 KB."""

    size = 0

    def write(self, chunk):
        self.size += len(chunk)
        if self.size >= 200_000:
            raise Enough


def everyday(library):
    """The line of every guide, which wants a file with picture and sound."""

    def one(link):
        stream = library.YouTube(link).streams.get_highest_resolution()
        if stream is None:
            raise LookupError("get_highest_resolution() gave None")
        return stream

    return one


def any_file(library):
    """The easiest there is: whichever video file is listed, a silent one included."""
    return lambda link: library.YouTube(link).streams.filter(type="video").order_by("resolution").last()


def begins(stream):
    seen = Begins()
    stream = getattr(stream, "video_stream", None) or getattr(stream, "video", None) or stream  # pytube's pair, to be merged
    try:
        stream.stream_to_buffer(seen)
    except Enough:
        return
    if not seen.size:
        raise LookupError("an empty file")


import pytube
import pytubefix

ROWS = {
    f"pytube {pytube.__version__}, get_highest_resolution()": everyday(pytube),
    f"pytube {pytube.__version__}, any video file": any_file(pytube),
    f"pytubefix {pytubefix.__version__}, get_highest_resolution()": everyday(pytubefix),
    f"pytubefix {pytubefix.__version__}, any video file": any_file(pytubefix),
}
if os.environ.get("SUPRSONIC_API_KEY"):
    import pytube_suprsonic

    ROWS[f"pytube-suprsonic {pytube_suprsonic.__version__}, get_highest_resolution()"] = everyday(pytube_suprsonic)

lines = []
for name, choose in ROWS.items():
    said = {}

    def one(video):
        try:
            begins(choose(f"https://www.youtube.com/watch?v={video}"))
            said[video] = "arrived"
        except Exception as error:
            said[video] = f"{type(error).__name__}: {' '.join(str(error).split())[:160]}"

    paid = name.startswith("pytube-suprsonic")
    for group in [VIDEOS] if paid else [[v] for v in VIDEOS]:  # the free ones one after another, as gently as can be
        threads = [threading.Thread(target=one, args=(v,), daemon=True) for v in group]
        [t.start() for t in threads]
        [t.join(180 if paid else 60) for t in threads]
    said = {v: said.get(v, "no answer in time") for v in VIDEOS}
    lines.append(f"| {name} | {sum(a == 'arrived' for a in said.values())} of 8 |")
    print(lines[-1], json.dumps(said, ensure_ascii=False), flush=True)
if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
    Path(summary).write_text("| Library | Arrived |\n|---|---|\n" + "\n".join(lines) + "\n")

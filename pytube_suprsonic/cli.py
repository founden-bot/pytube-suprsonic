"""`from pytube.cli import on_progress`, as the guides of pytube and pytubefix have it."""

from __future__ import annotations

import shutil
import sys
from typing import Any


def display_progress_bar(bytes_received: int, filesize: int, ch: str = "█", scale: float = 0.55) -> None:
    columns = shutil.get_terminal_size().columns
    width = max(int(columns * scale), 1)
    filled = int(round(width * bytes_received / float(filesize or 1)))
    percent = round(100.0 * bytes_received / float(filesize or 1), 1)
    sys.stdout.write(f" ↳ |{ch * filled}{' ' * (width - filled)}| {percent}%\r")
    sys.stdout.flush()


def on_progress(stream: Any, chunk: bytes, bytes_remaining: int) -> None:
    display_progress_bar(stream.filesize - bytes_remaining, stream.filesize)

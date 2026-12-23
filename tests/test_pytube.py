"""python -m unittest tests/test_pytube.py: every call against a stand-in of the API and its files, on this machine."""

import io
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
import pytube_suprsonic as pytube
from pytube_suprsonic import Playlist, YouTube
from pytube_suprsonic.cli import on_progress
from pytube_suprsonic.exceptions import NoKey, PytubeError, RegexMatchError, VideoUnavailable

LINK = "https://www.youtube.com/watch?v=aqz-KE-bpKQ"
FILE = bytes(range(256)) * 10_000  # 2.5 MB: more than one piece
asked: list = []
answers: list = []  # what the API says next, before its usual answer


class Api(BaseHTTPRequestHandler):
    breaks = 0

    def log_message(self, *_):
        pass

    def say(self, status, body):
        body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        asked.append((self.path, body, self.headers["Authorization"], self.headers["User-Agent"]))
        if answers:
            return self.say(*answers.pop(0))
        if self.path.endswith("info"):
            data = {"title": "A/B: a test?", "duration_seconds": 634.6, "uploader": "Blender", "view_count": 12, "upload_date": "2014-11-10"}
            if "max_videos" in body:
                data = {"title": "A list", "uploader": "NASA", "videos": [{"url": LINK, "title": "One", "duration_seconds": 5}]}
            return self.say(200, {"success": True, "data": data, "credits_used": 1})
        data = {"download_url": f"{HOST}/file", "title": "A/B: a test?", "status": "done", "expires_at": "2026-12-23T15:33:23.337109+00:00"}
        self.say(200, {"success": True, "data": data, "credits_used": 2 if body.get("format") == "m4a" else 3})

    def do_GET(self):
        start, _, end = (self.headers.get("Range") or "bytes=0-").removeprefix("bytes=").partition("-")
        part = FILE[int(start) : int(end) + 1 if end else None]
        self.send_response(206 if self.headers.get("Range") else 200)
        self.send_header("Content-Length", str(len(part)))
        self.send_header("Content-Range", f"bytes {start}-{end}/{len(FILE)}")
        self.end_headers()
        if Api.breaks:
            Api.breaks -= 1
            part = part[: len(part) // 2]
        self.wfile.write(part)


server = ThreadingHTTPServer(("127.0.0.1", 0), Api)
HOST = f"http://127.0.0.1:{server.server_address[1]}"
threading.Thread(target=server.serve_forever, daemon=True).start()


class Case(unittest.TestCase):
    def setUp(self):
        asked.clear(), answers.clear()
        Api.breaks, YouTube.first = 0, None
        pytube.API, os.environ["SUPRSONIC_API_KEY"] = HOST, "omk_test"
        pytube.time.sleep = lambda _: None
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def test_the_line_everybody_has(self):
        path = YouTube(LINK).streams.get_highest_resolution().download(self.folder)
        self.assertEqual(path, os.path.join(self.folder, "AB a test.mp4"))
        self.assertEqual(Path(path).read_bytes(), FILE)
        self.assertEqual(asked, [("/download", {"url": LINK, "format": "mp4", "quality": "1080"}, "Bearer omk_test", f"pytube-suprsonic/{pytube.__version__}")])
        self.assertEqual(os.listdir(self.folder), ["AB a test.mp4"])

    def test_choices(self):
        s = YouTube("https://youtu.be/aqz-KE-bpKQ?t=3").streams
        self.assertEqual([s.get_by_itag(i).resolution for i in (18, 22, 37)], ["360p", "720p", "1080p"])
        self.assertEqual(s.get_by_resolution("720p").itag, 22)
        self.assertEqual(s.get_lowest_resolution().itag, 18)
        self.assertEqual(s.filter(only_audio=True).first().itag, 140)
        self.assertEqual(s.filter(progressive=True, file_extension="mp4").order_by("resolution").desc().first().itag, 37)
        self.assertEqual(s.filter(adaptive=True, only_video=True, res="1080p").first().itag, 137)
        self.assertEqual(s.filter(mime_type="audio/mp4").order_by("abr").last().itag, 140)
        self.assertIsNone(s.get_by_resolution("4320p"))
        self.assertIsNone(s.filter(file_extension="webm").first())
        self.assertIsNotNone(s.filter(custom_filter_functions=[lambda f: f.resolution == "480p"]).first())
        self.assertEqual(len(s), 9)
        self.assertEqual(asked, [])  # choosing costs nothing

    def test_sound_name_and_callbacks(self):
        seen, done = [], []
        yt = YouTube(LINK, on_progress_callback=lambda s, c, left: seen.append((s.filesize, left)), on_complete_callback=lambda s, p: done.append(p))
        path = yt.streams.get_audio_only().download(output_path=self.folder, filename="song.m4a", filename_prefix="1 ")
        self.assertEqual(path, os.path.join(self.folder, "1 song.m4a"))
        self.assertEqual(seen[-1], (len(FILE), 0))
        self.assertGreater(len(seen), 1)
        self.assertEqual(done, [path])
        self.assertEqual(asked[0][1], {"url": LINK, "format": "m4a"})

    def test_the_order_of_both_packages(self):
        a, b = (lambda *_: None), (lambda *_: None)
        self.assertEqual((YouTube(LINK, a, b)._on_progress, YouTube(LINK, a, b)._on_complete), (a, b))
        self.assertIs(YouTube(LINK, "WEB", on_progress_callback=on_progress)._on_progress, on_progress)
        YouTube(LINK, use_oauth=True, allow_oauth_cache=True, use_po_token=True, proxies={})

    def test_a_file_that_is_there_costs_nothing(self):
        Path(self.folder, "v.mp4").write_bytes(b"here")
        self.assertTrue(YouTube(LINK).streams.first().download(self.folder, "v.mp4").endswith("v.mp4"))
        self.assertEqual(asked, [])
        YouTube(LINK).streams.first().download(self.folder, "v.mp4", skip_existing=False)
        self.assertEqual(Path(self.folder, "v.mp4").read_bytes(), FILE)

    def test_a_connection_that_breaks_goes_on_where_it_stopped(self):
        Api.breaks = 2
        buffer = io.BytesIO()
        YouTube(LINK).streams.get_by_itag(22).stream_to_buffer(buffer)
        self.assertEqual(buffer.getvalue(), FILE)
        self.assertEqual(b"".join(YouTube(LINK).streams[0].iter_chunks()), FILE)

    def test_a_long_video_is_waited_for(self):
        answers.append((200, {"success": True, "data": {"status": "processing", "job_id": "vdl_1", "retry_after_seconds": 10}}))
        answers.append((429, {"success": False, "error": {"status": 429, "retry_after_seconds": 5}}))
        stream = YouTube(LINK).streams.get_highest_resolution()
        self.assertEqual((stream.filesize, stream.filesize_mb, stream.credits), (len(FILE), 2.441, 3))
        self.assertEqual([a[1] for a in asked[1:]], [{"job_id": "vdl_1"}] * 2)
        self.assertEqual(stream.expiration.year, 2026)

    def test_details_are_asked_once(self):
        yt = YouTube(LINK)
        self.assertEqual((yt.title, yt.length, yt.author, yt.views, yt.publish_date.year), ("A/B: a test?", 635, "Blender", 12, 2014))
        self.assertEqual(len(asked), 1)
        self.assertEqual(yt.streams[0].default_filename, "AB a test.mp4")

    def test_a_playlist(self):
        playlist = Playlist(f"{LINK}&list=PL123")
        self.assertEqual((list(playlist), playlist.title, playlist.length), ([LINK], "A list", 1))
        self.assertEqual([(v.title, v.length) for v in playlist.videos], [("One", 5)])
        self.assertEqual(asked[0][1], {"url": "https://www.youtube.com/playlist?list=PL123", "max_videos": 200})
        self.assertEqual(len(asked), 1)

    def test_what_goes_wrong(self):
        with self.assertRaises(RegexMatchError):
            YouTube("https://www.youtube.com/")
        answers.append((402, {"success": False, "error": {"status": 402, "detail": "No credits left.", "payment_url": "https://pay"}}))
        with self.assertRaises(VideoUnavailable) as caught:
            YouTube(LINK).streams.first().download(self.folder)
        self.assertEqual((str(caught.exception), caught.exception.status_code, caught.exception.payment_url), ("No credits left. https://pay", 402, "https://pay"))
        self.assertEqual(os.listdir(self.folder), [])
        del os.environ["SUPRSONIC_API_KEY"]
        with self.assertRaises(NoKey) as caught:
            YouTube(LINK).check_availability()
        self.assertIsInstance(caught.exception, PytubeError)

    def test_every_error_name_people_catch(self):
        from pytube_suprsonic.exceptions import AgeRestrictedError, BotDetection, MaxRetriesExceeded, VideoPrivate

        for name in (AgeRestrictedError, BotDetection, VideoPrivate, MaxRetriesExceeded):
            self.assertTrue(issubclass(name, PytubeError))

    def test_other_sites(self):
        link = "https://www.tiktok.com/@duolingo/video/7400000000000000000"
        YouTube(link).streams.first().download(self.folder, "t.mp4")
        self.assertEqual(asked[0][1]["url"], link)

    def test_pytube_first(self):
        class Theirs:
            refuses, breaks = False, False

            def __init__(self, url, on_progress_callback=None):
                self.title, self.streams = "Free", self
                if Theirs.refuses:
                    raise RuntimeError("Sign in to confirm you're not a bot")

            def get_by_resolution(self, resolution):
                return self

            def download(self, output_path, filename=None, filename_prefix=None, timeout=None, max_retries=0):
                path = Path(output_path, filename or "Free.mp4")
                path.write_bytes(b"free")
                if Theirs.breaks:
                    raise OSError("HTTP Error 403: Forbidden")
                return str(path)

        YouTube.first = Theirs
        self.assertEqual(Path(YouTube(LINK).streams.get_by_resolution("720p").download(self.folder)).read_bytes(), b"free")
        self.assertEqual(asked, [])
        for Theirs.refuses, Theirs.breaks in ((False, True), (True, False)):
            path = YouTube(LINK).streams.get_by_resolution("720p").download(self.folder, f"{Theirs.refuses}.mp4")
            self.assertEqual(Path(path).read_bytes(), FILE)
        self.assertEqual(len(asked), 2)
        self.assertEqual(sorted(os.listdir(self.folder)), ["False.mp4", "Free.mp4", "True.mp4"])


if __name__ == "__main__":
    unittest.main()

"""The errors of pytube and pytubefix, by the names their code is caught with."""

from __future__ import annotations


class PytubeError(Exception):
    """Every error of this package."""


PytubeFixError = PytubeError


class ExtractError(PytubeError):
    pass


class RegexMatchError(ExtractError):
    """The link holds no video."""

    def __init__(self, caller: str, pattern: str):
        super().__init__(f"{caller}: could not find match for {pattern}")
        self.caller, self.pattern = caller, pattern


class VideoUnavailable(PytubeError):
    """The video did not arrive. Nothing was charged. `status_code` and `payment_url` (where to buy credits, when they
    ran out) are what the API answered."""

    def __init__(self, video_id: str, message: str = "", status_code: int | None = None, payment_url: str | None = None):
        super().__init__(message or f"{video_id} is unavailable")
        self.video_id, self.status_code, self.payment_url = video_id, status_code, payment_url
        self.error_string = str(self)


class NoKey(PytubeError):
    """There is no key in SUPRSONIC_API_KEY."""


class NotReady(PytubeError):
    """The file was not ready in time. Asked for again, it is handed over: it is kept, and charged once."""


class Unreachable(PytubeError):
    """The API could not be reached."""


# Whatever YouTube's reason, a video that did not arrive is one error here. Code that catches it by a narrower name still does.
AccountTerminated = AgeCheckRequiredAccountError = AgeCheckRequiredError = AgeRestrictedError = BotDetection = VideoUnavailable
InnerTubeResponseError = LiveStreamEnded = LiveStreamError = LiveStreamOffline = LoginRequired = MembersOnly = VideoUnavailable
PlaylistUnavailable = PoTokenRequired = RecordingUnavailable = UnknownVideoError = VideoBlockedByCopyright = VideoUnavailable
VideoPrivate = VideoRegionBlocked = VideoRemovedByUploader = VideoRemovedByYouTubeForViolatingTOS = VideoUnavailable
MaxRetriesExceeded = Unreachable
FFmpegError = FFmpegNotFound = HTMLParseError = InterpretationError = SABRError = ExtractError

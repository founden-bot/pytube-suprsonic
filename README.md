# pytube-suprsonic

The `YouTube`, `Playlist` and `Channel` of [pytube](https://pypi.org/project/pytube/) and
[pytubefix](https://pypi.org/project/pytubefix/), giving one MP4 with picture and sound, also on servers.

Code that downloaded a video with them for years now stops with one of these:

```
AttributeError: 'NoneType' object has no attribute 'download'
urllib.error.HTTPError: HTTP Error 403: Forbidden
pytubefix.exceptions.BotDetection: This request was detected as a bot
```

Change one line, and the rest of your code stays as it is:

```diff
- from pytube import YouTube
+ from pytube_suprsonic import YouTube
```

```python
from pytube_suprsonic import YouTube

yt = YouTube("https://www.youtube.com/watch?v=aqz-KE-bpKQ")
yt.streams.get_highest_resolution().download(output_path="videos")
```

The file is fetched by [Suprsonic's video download API](https://suprsonic.ai/apis/video-download?utm_source=pytube&utm_medium=readme),
so it does not matter whether YouTube lets your server in. There are no cookies, no tokens, no proxy and no FFmpeg to look after,
and the package has no dependencies. It runs on Python 3.10 and newer: a VPS, Docker, AWS Lambda, Colab, Streamlit or a GitHub Action.

## Install

```bash
pip install pytube-suprsonic
export SUPRSONIC_API_KEY=omk_...
```

A key comes with 25 free credits, enough for 8 videos, and needs no card:
[get a key](https://suprsonic.ai/get-api-key?utm_source=pytube&utm_medium=readme).

## What works on a server

On 23 December 2026 we asked for eight public YouTube videos from eight of GitHub's cloud machines, with the newest version of each
package. [The runs are public](https://github.com/founden-bot/pytube-suprsonic/actions/workflows/measure.yml):

| Package and call | Videos that arrived, of 64 | What it said otherwise |
|---|---|---|
| `pytube` 16.2.1, `get_highest_resolution()` | 7 | HTTP Error 404: Not Found, or 403: Forbidden |
| `pytubefix` 11.5.0, `get_highest_resolution()` | 0 | detected as a bot, 403: Forbidden, or `None` |
| `pytubefix` 11.5.0, any video file, also a silent one | 7 | detected as a bot, or 403: Forbidden |
| `pytube-suprsonic`, `get_highest_resolution()` | 64 | |

From a home connection it is another story: `pytube` 16.2.1 got all eight there, with FFmpeg installed to join picture and sound.
**If your code only runs at home, run `pip install -U pytube`. It is free.** Version 15.0.0 of 2023, which many projects still have,
gets none ("HTTP Error 400: Bad Request").

What each error means, and every other way that still works:
[pytube not working](https://suprsonic.ai/articles/pytube-not-working-python-youtube-download?utm_source=pytube&utm_medium=readme).

## Free where YouTube lets you in

Hand over pytube once and it is asked first. What YouTube refuses comes through Suprsonic, from the same call:

```python
import pytube
from pytube_suprsonic import YouTube

YouTube.first = pytube.YouTube  # or pytubefix.YouTube
```

## What is the same

- `YouTube(url)` with `on_progress_callback` and `on_complete_callback`, and `YouTube.from_id`
- `yt.streams` with `filter`, `order_by`, `desc`, `first`, `last`, `get_by_itag`, `get_by_resolution`, `get_highest_resolution`,
  `get_lowest_resolution` and `get_audio_only`
- `stream.download(output_path, filename, filename_prefix, skip_existing)`, `stream_to_buffer`, `filesize`, `default_filename`
- `yt.title`, `author`, `length`, `views`, `publish_date`, `thumbnail_url`
- `Playlist(url)` and `Channel(url)`: `video_urls`, `videos`, `title`, up to 200 videos
- `pytube_suprsonic.exceptions`, with the names of both packages, and `pytube_suprsonic.cli.on_progress`

## What is different

- **One MP4 with picture and sound, up to 1080p**, where YouTube only has them apart. A video smaller than the size you choose comes
  at the size it has.
- **Choosing is free, the file is made when you save it.** The first bytes take about 5 to 30 seconds; an hour-long video can take a
  few minutes.
- The files on offer are always the same: 1080p, 720p, 480p and 360p (itags 37, 22, 59 and 18), the picture by itself (137, 136, 135
  and 134) and the sound as M4A (140).
- `use_oauth`, `use_po_token`, `proxies` and the name of a client are accepted and not used. They are never sent on.
- Captions, chapters, search and live streams are not in it, nor are private videos.
- **More sites:** `YouTube()` also takes public TikTok, Instagram, Facebook, X and Vimeo links.

## What it costs

| | |
|---|---|
| A video, whatever its length (up to 12 hours and 2 GB) | 3 credits |
| Its sound only (`get_audio_only()`) | 2 credits |
| Its title, author, length and views, when you have not downloaded it | 1 credit |
| A playlist or channel, up to 200 videos with their titles | 1 credit |
| The same file again within an hour | nothing |
| A video that does not arrive, or that pytube got by itself | nothing |

500 credits are $9 once, valid for 12 months: about 166 videos. Monthly plans bring a video to about $0.03
([prices](https://suprsonic.ai/plans?utm_source=pytube&utm_medium=readme)). `stream.credits` says what a file cost.

## When something goes wrong

Every error is a `PytubeError`, so the `except` you have still works:

| | |
|---|---|
| `NoKey` | No key in `SUPRSONIC_API_KEY` |
| `VideoUnavailable` | The API's answer is in the message. Out of credits, `payment_url` is where to buy more. Nothing was charged. |
| `NotReady` | The file was not ready after 20 minutes. Ask again: it is kept for you, and charged once. |
| `Unreachable` | The API could not be reached, or the file not read to its end |

## Good to know

- The video's address is sent to Suprsonic, with your key. Nothing else is.
- Download only what you have the right to. The sites' own terms apply to you.
- Using yt-dlp instead? There is [a plugin](https://github.com/founden-bot/yt-dlp-suprsonic) that does the same. In Node, there is
  [ytdl-core-suprsonic](https://github.com/founden-bot/ytdl-core-suprsonic).
- Not affiliated with pytube, pytubefix or YouTube. Made by
  [Suprsonic](https://suprsonic.ai/?utm_source=pytube&utm_medium=readme); questions to support@suprsonic.ai or the
  [issues](https://github.com/founden-bot/pytube-suprsonic/issues).

MIT license.

## Live Browser Tools, 17 Agent Skills & Workflow Templates (Suprsonic)

Test every capability interactively in the browser or drop straight into Claude Code, Cursor, n8n, Make.com, or keyless x402 / Stripe MPP:

- **All 28 Unified APIs & Free API Key (25 credits, no card):** [suprsonic.ai/apis](https://suprsonic.ai/apis) · [suprsonic.ai/get-api-key](https://suprsonic.ai/get-api-key)
- **Live Browser Tools (CSV/JSON export, $0 on failures):** [Deep Research](https://suprsonic.ai/deep-research) · [Structured JSON Extractor](https://suprsonic.ai/json-extractor) · [File Converter (17 formats)](https://suprsonic.ai/file-converter) · [People Enrichment](https://suprsonic.ai/people-enrichment) · [Company Enrichment](https://suprsonic.ai/company-enrichment) · [Google Maps Scraper](https://suprsonic.ai/google-maps-scraper) · [Invoice OCR](https://suprsonic.ai/invoice-parser) · [Background Remover](https://suprsonic.ai/background-remover) · [Text to Speech](https://suprsonic.ai/text-to-speech) · [AI Image Generator](https://suprsonic.ai/ai-image-generator) · [Sound Effects](https://suprsonic.ai/sound-effects-generator) · [Domain Checker](https://suprsonic.ai/domain-checker)
- **17 Ready-to-Use Agent Skills (Claude Code / Cursor / Codex):** [github.com/founden-bot/suprsonic-skills](https://github.com/founden-bot/suprsonic-skills)
- **12 Importable n8n Workflow Templates & Verified Node (`n8n-nodes-suprsonic`):** [github.com/founden-bot/n8n-suprsonic-workflows](https://github.com/founden-bot/n8n-suprsonic-workflows) · [suprsonic.ai/integrations/n8n](https://suprsonic.ai/integrations/n8n)
- **20+ Interactive Hugging Face Spaces:** [huggingface.co/suprsonic](https://huggingface.co/suprsonic)

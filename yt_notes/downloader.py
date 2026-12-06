from datetime import date

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

from yt_notes.models import ToolError

MAX_MINUTES = 120
# Use Node.js if deno is missing; YouTube needs a JS runtime for some formats.
BASE_OPTS = {"quiet": True, "js_runtimes": {"deno": {}, "node": {}}}
# Prefer English audio: some videos have several tracks (e.g. Tamil original + English dub).
VIDEO_FORMAT = ("bv*[height<=1080][ext=mp4]+ba[ext=m4a][language^=en]/bv*[height<=1080][ext=mp4]+ba[ext=m4a]"
                "/b[height<=1080][ext=mp4]/bv*[height<=1080]+ba/b")


class Downloader:
    """Gets metadata, the video file and English captions from YouTube (yt-dlp)."""

    def __init__(self, url):
        self.url = url
        self.info = None

    def fetch_meta(self):
        try:
            with YoutubeDL({**BASE_OPTS, "noplaylist": True}) as ydl:
                self.info = ydl.extract_info(self.url, download=False)
        except DownloadError as e:
            raise ToolError(f"Cannot open this video: {e}") from None
        self._check_supported()
        return {
            "id": self.info["id"],
            "title": self.info.get("title", ""),
            "channel": self.info.get("channel") or self.info.get("uploader", ""),
            "duration": self.info.get("duration") or 0,
            "url": self.info.get("webpage_url", self.url),
            "generated": date.today().isoformat(),
        }

    def download_video(self, ws):
        if ws.has("video.mp4"):
            return
        opts = {
            **BASE_OPTS,
            "format": VIDEO_FORMAT,
            "outtmpl": str(ws.path("video.%(ext)s")),
            "merge_output_format": "mp4",
            "postprocessors": [{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}],
            "noprogress": True,
            "progress_hooks": [self._show_progress],
        }
        with YoutubeDL(opts) as ydl:
            ydl.download([self.info["webpage_url"]])
        print()

    def download_captions(self, ws):
        """Saves captions.en.json3. Returns 'manual', 'auto' or None."""
        if ws.has("captions.en.json3"):
            return "cached"
        url, kind = self._pick_captions()
        if not url:
            return None
        with YoutubeDL(BASE_OPTS) as ydl:
            data = ydl.urlopen(url).read()
        ws.tmp("captions.en.json3").write_bytes(data)
        ws.commit("captions.en.json3")
        return kind

    # --- helpers ---

    def _check_supported(self):
        if self.info.get("_type") == "playlist":
            raise ToolError("Playlists are not supported. Use a single video URL.")
        if self.info.get("is_live"):
            raise ToolError("Live streams are not supported.")
        minutes = (self.info.get("duration") or 0) / 60
        if minutes > MAX_MINUTES:
            print(f"Warning: video is {minutes:.0f} min (target is up to {MAX_MINUTES}). Continuing.")

    def _pick_captions(self):
        manual = self.info.get("subtitles") or {}
        auto = self.info.get("automatic_captions") or {}
        if self._spoken_in_other_language(auto):
            print("Video was originally in another language: English captions are translations, using Whisper.")
            return None, None
        for tracks, kind, langs in [(manual, "manual", ["en", "en-US", "en-GB"]),
                                    (auto, "auto", ["en-orig", "en"])]:
            for lang in langs:
                url = self._json3_url(tracks.get(lang, []))
                if url:
                    return url, kind
        return None, None

    def _spoken_in_other_language(self, auto):
        """True if the video was recorded in a language other than English (R2.5).
        yt-dlp's 'language' is the original spoken language. Without it, fall back to the
        '<lang>-orig' caption tracks (dubbed videos have one per dub, so any 'en-orig' means English)."""
        lang = self.info.get("language")
        if not lang:
            origs = [k[:-len("-orig")] for k in auto if k.endswith("-orig")]
            lang = "en" if not origs or any(o.startswith("en") for o in origs) else origs[0]
        return not lang.lower().startswith("en")

    @staticmethod
    def _json3_url(formats):
        return next((f["url"] for f in formats if f.get("ext") == "json3"), None)

    @staticmethod
    def _show_progress(d):
        if d["status"] == "downloading":
            done, total = d.get("downloaded_bytes", 0), d.get("total_bytes") or d.get("total_bytes_estimate")
            if total:
                print(f"\r  downloading {d['info_dict'].get('format_id', '')}: {done / total:5.1%}", end="")

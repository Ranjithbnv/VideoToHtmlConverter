import json
import os
import re
import subprocess
from dataclasses import asdict
from pathlib import Path

import numpy as np

from yt_notes.models import ToolError, TranscriptLine

WORD_SECONDS = 0.4  # rough length of the last spoken word in a caption line
LEADING_PUNCT = re.compile(r"^([.,!?;:]+)\s*")


class AudioProcessor:
    """All transcript work: captions (json3) or Whisper, plus pauses in speech."""

    def __init__(self, ws, min_fragment=1.0, min_pause=0.6, whisper_model="small.en"):
        self.ws = ws
        self.whisper_model = whisper_model
        self.min_fragment = min_fragment  # seconds; shorter lines are joined to the previous one
        self.min_pause = min_pause        # seconds of silence that count as a pause

    def get_transcript(self, caption_kind="auto"):
        """Returns (lines, source). Cached in transcript.json."""
        if self.ws.has("transcript.json"):
            data = self.ws.load_json("transcript.json")
            return [TranscriptLine(**d) for d in data["lines"]], data["source"]
        if self.ws.has("captions.en.json3"):
            lines = self._clean(self._parse_json3(self.ws.path("captions.en.json3")))
            source = f"youtube-{caption_kind}"
        else:
            lines, source = self._transcribe_whisper(), "whisper"
        self.ws.save_json("transcript.json", {"source": source, "lines": [asdict(x) for x in lines]})
        return lines, source

    def find_pauses(self, lines):
        """Middle of every gap of at least min_pause seconds between lines."""
        return [round((a.end + b.start) / 2, 2)
                for a, b in zip(lines, lines[1:]) if b.start - a.end >= self.min_pause]

    # --- helpers ---

    def _parse_json3(self, path):
        events = json.loads(path.read_text(encoding="utf-8"))["events"]
        lines = [self._event_to_line(e) for e in events if e.get("segs")]
        lines = [x for x in lines if x.text]
        for a, b in zip(lines, lines[1:]):
            a.end = min(a.end, b.start)  # auto captions overlap while they roll
        return lines

    @staticmethod
    def _event_to_line(event):
        start = event["tStartMs"] / 1000
        end = start + event.get("dDurationMs", 0) / 1000
        segs = event["segs"]
        if len(segs) > 1:  # word timings: the line ends just after its last word
            end = min(end, start + segs[-1].get("tOffsetMs", 0) / 1000 + WORD_SECONDS)
        text = " ".join("".join(s.get("utf8", "") for s in segs).split())
        return TranscriptLine(round(start, 2), round(end, 2), text)

    def _clean(self, lines):
        """Drop repeats, move stray leading punctuation back, join short fragments. Words never change."""
        out = []
        for line in lines:
            if out:
                self._move_leading_punct(out[-1], line)
            if not line.text:
                continue
            if out and (line.text == out[-1].text or self._is_fragment(out[-1], line)):
                self._join(out[-1], line)
            else:
                out.append(line)
        return out

    def _is_fragment(self, prev, line):
        """A short line that follows on without a pause."""
        return line.end - line.start < self.min_fragment and line.start - prev.end < self.min_pause

    @staticmethod
    def _move_leading_punct(prev, line):
        m = LEADING_PUNCT.match(line.text)
        if m:
            prev.text += m.group(1)
            line.text = line.text[m.end():]

    @staticmethod
    def _join(prev, line):
        if line.text != prev.text:
            prev.text += " " + line.text
        prev.end = max(prev.end, line.end)

    def _transcribe_whisper(self):
        """Speech-to-text on the English audio with faster-whisper (optional dependency)."""
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            raise ToolError("No usable English captions. Install Whisper: pip install faster-whisper") from None
        audio = self._load_audio()
        model, device = self._load_model(WhisperModel)
        print(f"Transcribing with Whisper ({self.whisper_model}, {device}).")
        segments, info = model.transcribe(audio, vad_filter=True, word_timestamps=True)
        lines = [self._whisper_line(s, info.duration) for s in segments]
        print()
        return self._clean([x for x in lines if x.text])

    def _load_model(self, WhisperModel):
        """NVIDIA GPU if it works, else CPU. The model downloads once on first use."""
        self._add_cuda_dlls()
        try:
            model = WhisperModel(self.whisper_model, device="cuda", compute_type="float16")
            list(model.transcribe(np.zeros(16000, np.float32))[0])  # missing DLLs only fail when it runs
            return model, "GPU"
        except (RuntimeError, ValueError) as e:
            print(f"GPU not available ({e}). Using CPU, which is slower.")
            return WhisperModel(self.whisper_model, device="cpu", compute_type="int8"), "CPU"

    @staticmethod
    def _add_cuda_dlls():
        """Let Windows find the pip-installed NVIDIA DLLs (nvidia-cublas-cu12) in the venv."""
        try:
            import nvidia
        except ImportError:
            return
        for bin_dir in (d for root in nvidia.__path__ for d in Path(root).glob("*/bin")):
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ["PATH"]

    def _load_audio(self):
        """ffmpeg decodes the audio to 16 kHz mono samples, the format Whisper expects."""
        cmd = ["ffmpeg", "-v", "error", "-i", str(self.ws.path("video.mp4")),
               "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"]
        try:
            raw = subprocess.run(cmd, check=True, capture_output=True).stdout
        except (FileNotFoundError, subprocess.CalledProcessError) as e:
            raise ToolError(f"ffmpeg could not read the audio: {e}") from None
        return np.frombuffer(raw, np.int16).astype(np.float32) / 32768

    @staticmethod
    def _whisper_line(seg, duration):
        print(f"\r  transcribed {seg.end / duration:5.1%}", end="")
        # Word times end a line at its last spoken word, so pauses between lines show up.
        start, end = (seg.words[0].start, seg.words[-1].end) if seg.words else (seg.start, seg.end)
        return TranscriptLine(round(start, 2), round(end, 2), seg.text.strip())

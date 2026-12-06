"""yt-notes: turn a YouTube coding video into one HTML page of screenshots and transcript.

    python main.py run <url> [--density low|medium|high] [--min-show S] [--max-gap S]
                             [--out DIR] [--force] [--debug]
    python main.py render <video-folder>
"""
import argparse
import shutil
import sys
from pathlib import Path

from yt_notes.audio import AudioProcessor
from yt_notes.downloader import Downloader
from yt_notes.models import ToolError
from yt_notes.renderer import HtmlRenderer
from yt_notes.segments import SegmentBuilder
from yt_notes.video import VideoProcessor
from yt_notes.workspace import Workspace, video_folder


class Pipeline:
    """Runs the five stages. Each stage is skipped if its output file already exists (resume)."""

    def __init__(self, args):
        self.args = args

    def run(self):
        self._stage(1, "Download")
        dl = Downloader(self.args.url)
        meta = dl.fetch_meta()
        ws = Workspace(video_folder(self.args.out, meta))
        if self.args.force:
            ws.clear()
        meta = self._download(dl, ws, meta)

        self._stage(2, "Transcript")
        audio = AudioProcessor(ws)
        lines, source = audio.get_transcript(meta.get("captions") or "auto")
        print(f"  {len(lines)} lines from {source}")

        self._stage(3, "Scene analysis")
        vp = VideoProcessor(ws, self.args.density, self.args.min_show, self.args.max_gap)
        scores, shots = vp.analyse()
        print(f"  {len(shots)} distinct screens")

        self._stage(4, "Screenshots and segments")
        builder = SegmentBuilder(ws)
        if ws.has("segments.json"):
            segments = builder.load()
        else:
            segments = self._make_segments(ws, vp, scores, shots, builder, lines, audio.find_pauses(lines))
        print(f"  {len(segments)} segments")

        self._stage(5, "Render")
        print(f"  Done: {HtmlRenderer(ws).render(meta, segments, source)}")

    def render(self):
        if not Path(self.args.folder).is_dir():
            raise ToolError(f"Folder not found: {self.args.folder}")
        ws = Workspace(self.args.folder)
        for name in ("meta.json", "segments.json", "transcript.json"):
            if not ws.has(name):
                raise ToolError(f"{ws.path(name)} is missing. Run 'python main.py run <url>' first.")
        source = ws.load_json("transcript.json")["source"]
        segments = SegmentBuilder(ws).load()
        print(f"Done: {HtmlRenderer(ws).render(ws.load_json('meta.json'), segments, source)}")

    # --- helpers ---

    @staticmethod
    def _stage(n, name):
        print(f"[{n}/5] {name}")

    @staticmethod
    def _download(dl, ws, meta):
        old = ws.load_json("meta.json") if ws.has("meta.json") else {}
        kind = dl.download_captions(ws)
        meta["captions"] = old.get("captions") if kind == "cached" else kind
        ws.save_json("meta.json", meta)
        dl.download_video(ws)
        return meta

    def _make_segments(self, ws, vp, scores, shots, builder, lines, pauses):
        duration = len(scores) / vp.fps
        cuts = vp.find_cuts(scores, shots)
        captures = vp.pick_captures(scores, shots, cuts)
        cuts, captures = self._grab_screenshots(ws, vp, cuts, captures)
        if self.args.debug:
            vp.save_debug_chart(scores, cuts, captures)
        segments = builder.build(cuts, captures, lines, pauses, duration)
        builder.save(segments)
        return segments

    @staticmethod
    def _grab_screenshots(ws, vp, cuts, captures):
        """Saves frames/NNN.jpg. A near-duplicate of the previous shot merges the two segments (R3.6)."""
        shutil.rmtree(ws.path("frames"), ignore_errors=True)
        kept_cuts, kept_caps = [], []
        for i, t in enumerate(captures):
            name, prev = f"frames/{len(kept_caps) + 1:03d}.jpg", f"frames/{len(kept_caps):03d}.jpg"
            vp.grab_frame(t, name)
            if kept_caps and vp.is_duplicate(prev, name):
                ws.path(name).replace(ws.path(prev))  # keep the later, more complete shot
                kept_caps[-1] = t
            else:
                kept_cuts += [cuts[i - 1]] if i else []
                kept_caps.append(t)
            print(f"\r  screenshots {i + 1}/{len(captures)}", end="")
        print()
        return kept_cuts, kept_caps


def parse_args(argv):
    p = argparse.ArgumentParser(prog="main.py", description="YouTube coding video -> HTML notes")
    sub = p.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="download, analyse and render a video")
    run.add_argument("url")
    run.add_argument("--density", choices=["low", "medium", "high"], default="medium")
    run.add_argument("--min-show", type=float, help="seconds a screen must stay up to get its own screenshot")
    run.add_argument("--max-gap", type=float, help="max seconds between screenshots")
    run.add_argument("--out", default="output", help="output folder (default: output)")
    run.add_argument("--force", action="store_true", help="redo everything except the download")
    run.add_argument("--debug", action="store_true", help="also write debug/scores.png")
    render = sub.add_parser("render", help="rebuild the HTML page from saved data")
    render.add_argument("folder", help='e.g. "output/<title> [<video-id>]"')
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        getattr(Pipeline(args), args.command)()
    except ToolError as e:
        sys.exit(f"Error: {e}")
    except KeyboardInterrupt:
        sys.exit("\nStopped. Run the same command again to continue where it left off.")


if __name__ == "__main__":
    main()

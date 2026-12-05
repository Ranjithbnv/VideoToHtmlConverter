from dataclasses import dataclass


class ToolError(Exception):
    """An expected problem (bad URL, missing ffmpeg...). main.py prints it and exits."""


@dataclass
class TranscriptLine:
    start: float  # seconds
    end: float
    text: str


@dataclass
class Segment:
    id: int
    start: float    # segment start (seconds)
    end: float      # segment end (seconds)
    capture: float  # when the screenshot was taken (seconds)
    image: str      # relative path, e.g. "frames/007.jpg"
    text: str = ""  # exact transcript for this segment

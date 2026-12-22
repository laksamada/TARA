"""Conform the captured browser frames and music to the 60 second film timeline."""

import json
import shutil
import subprocess
from bisect import bisect_right
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAPTURE = ROOT / ".local/capture"
MEDIA = ROOT / "video/assets"


def conform():
    ffmpeg = shutil.which("ffmpeg") or ROOT / ".local/bin/ffmpeg.exe"
    markers = json.loads((CAPTURE / "markers.json").read_text(encoding="utf8"))
    if not markers["completed"]:
        raise ValueError("Use a complete browser recording")
    frames = sorted(markers["frames"], key=lambda pair: pair[1])
    stamps = [seconds for _, seconds in frames]
    with subprocess.Popen([
        ffmpeg, "-v", "error", "-y", "-f", "image2pipe", "-framerate", "30",
        "-vcodec", "png", "-i", "-", "-an", "-c:v", "libx264", "-crf", "10",
        "-pix_fmt", "yuv420p", "-preset", "veryfast", "-g", "15", "-movflags",
        "+faststart", MEDIA / "footage/live.mp4"
    ], stdin=subprocess.PIPE) as encoder:
        for index in range(360):
            position = max(0, bisect_right(stamps, index / 30) - 1)
            encoder.stdin.write((CAPTURE / frames[position][0]).read_bytes())
        encoder.stdin.close()
        if encoder.wait() != 0:
            raise RuntimeError("Unable to encode the browser session")

    subprocess.run([
        ffmpeg, "-v", "error", "-y", "-i", MEDIA / "audio/pale-blue-hour.m4a",
        "-t", "60", "-af", "afade=t=in:st=0:d=0.14,afade=t=out:st=58.1:d=1.9",
        "-ar", "48000", "-ac", "2", MEDIA / "audio/bed.wav"
    ], check=True)


if __name__ == "__main__":
    conform()

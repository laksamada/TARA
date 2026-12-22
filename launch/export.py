"""Package a render with optional caption tracks while preserving the original audio and video streams."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from cues import HERE
from verify import execute, hashes


def boxes(raw, start, end):
    while start < end:
        n = int.from_bytes(raw[start:start+4], "big")
        if n < 8 or start+n > end:
            raise ValueError("Expected ordinary 32-bit MP4 boxes in the local render")
        yield raw[start+4:start+8], start+8, start+n
        start += n


def optional_subtitles(path):
    # MOV muxers can re-enable the sole track of each kind. Only touch our mov_text track's tkhd flag.
    streams = json.loads(execute("ffprobe", "-show_streams", "-of", "json", path))["streams"]
    sub, = [s for s in streams if s["codec_name"] == "mov_text"]
    if not sub["disposition"]["default"]:
        return
    raw = bytearray(path.read_bytes())
    target = int(sub["id"], 0)
    _, begin, end = next(b for b in boxes(raw, 0, len(raw)) if b[0] == b"moov")
    changes = 0
    for kind, start, stop in boxes(raw, begin, end):
        if kind != b"trak":
            continue
        _, head, _ = next(b for b in boxes(raw, start, stop) if b[0] == b"tkhd")
        track_id = head + {0:12, 1:20}[raw[head]]
        if int.from_bytes(raw[track_id:track_id+4], "big") == target:
            raw[head+3] &= 0xfe
            changes += 1
    if changes != 1:
        raise ValueError("Could not identify the subtitle track")
    path.write_bytes(raw)


def package(lang, master):
    name = "TARA-" + lang.upper()
    code = "ind" if lang == "id" else "eng"
    with TemporaryDirectory(dir=HERE/"renders") as temp:
        out = Path(temp)/(name+".mp4")
        execute("ffmpeg", "-i", master, "-i", HERE/"captions"/(name+".srt"),
                "-map", "0:v:0", "-map", "0:a:0", "-map", "1:0", "-c:v", "copy", "-c:a", "copy",
                "-c:s", "mov_text", "-metadata", "title=Tara | IT Ticket Resolution Engine",
                "-metadata", "comment=ElevenLabs voice. Original Tara score.",
                "-metadata:s:s:0", "language="+code, "-metadata:s:a:0", "language="+code,
                "-disposition:s:0", "0", "-movflags", "+faststart", out)
        optional_subtitles(out)
        streams = json.loads(execute("ffprobe","-show_streams","-of","json",out))["streams"]
        if streams[2]["disposition"]["default"] or hashes(master) != hashes(out):
            raise ValueError("Check track flags and media integrity before release")
        out.replace(HERE/out.name)
        print("Packaged", name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("language", choices=("id", "en"))
    parser.add_argument("render", type=Path)
    args = parser.parse_args()
    package(args.language, args.render)

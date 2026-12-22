"""Decode each export, check captions against the recorded script and save portable evidence."""
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from cues import HERE, TOTAL, evidence

ROOT = HERE.parent
BIN = ROOT / ".local/bin"


def execute(name, *args):
    app = shutil.which(name) or str(BIN / (name+".exe"))
    return subprocess.check_output([app, "-v", "error", *args]).decode("utf-8").replace("\r\n","\n")


def hashes(path):
    lines = execute("ffmpeg", "-i", path, "-map", "0:v", "-map", "0:a", "-c", "copy",
                    "-f", "streamhash", "-hash", "sha256", "-")
    return [line.split("=")[1] for line in lines.splitlines()]


def verify(lang):
    name = "TARA-" + lang.upper()
    path = HERE / (name+".mp4")
    streams = json.loads(execute("ffprobe", "-show_streams", "-of", "json", path))["streams"]
    v, a, s = streams
    assert [v["codec_name"], a["codec_name"], s["codec_name"]] == ["h264","aac","mov_text"]
    assert (v["width"],v["height"],v["avg_frame_rate"]) == (1920,1080,"60/1")
    assert int(v["nb_frames"]) == 60*TOTAL[lang] and float(v["duration"]) == TOTAL[lang]
    assert int(a["sample_rate"]) == 48000 and a["channels"] == 2
    assert abs(float(a["duration"])-TOTAL[lang]) < 1/60
    assert s["tags"]["language"] == a["tags"]["language"] == {"en":"eng","id":"ind"}[lang]
    assert not s["disposition"]["default"]
    execute("ffmpeg", "-xerror", "-i", path, "-map", "0:v", "-map", "0:a", "-f", "null", "-")
    text = execute("ffmpeg", "-i", path, "-map", "0:s:0", "-f", "srt", "-").strip()
    captions = (HERE/"captions"/(name+".srt")).read_text(encoding="utf8").strip()
    assert text == captions
    lines = [" ".join(block.splitlines()[2:]) for block in text.split("\n\n")]
    script = (HERE/"voice"/(lang+".txt")).read_text(encoding="utf8").strip().splitlines()
    assert lines == script
    streams = hashes(path)
    master = HERE/"renders"/(name+"-final.mp4")
    if master.exists():
        assert streams == hashes(master)
    result = dict(file=path.name, seconds=TOTAL[lang], width=v["width"], height=v["height"],
                  frames=int(v["nb_frames"]), fps=60, captions=len(lines), audio_hz=48000,
                  decoded=True, video_sha256=streams[0], audio_sha256=streams[1],
                  sha256=hashlib.sha256(path.read_bytes()).hexdigest(), bytes=path.stat().st_size)
    metrics = ROOT/(".local/audio-"+lang+"-final.json")
    scan = ROOT/(".local/launch-"+lang+".json")
    if scan.exists() and metrics.exists() and master.exists():
        data = json.loads(metrics.read_text(encoding="utf-8-sig"))["items"][0]
        review = json.loads(scan.read_text(encoding="utf-8-sig"))
        assert review["ok"] and not data["warnings"] and not data["loudness"]["clipping"]["count"]
        result["loudness"] = data["loudness"]
        result["hyperframes"] = {k: review[k]["ok"] for k in ("lint","layout","contrast","craft","runtime","motion")}
    return result


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run this check without Python -O.")
    evidence()
    result = {lang:verify(lang) for lang in TOTAL}
    data = json.dumps(result,indent=2)+"\n"
    if all("loudness" in fields for fields in result.values()):
        (ROOT/"reports/tara-video.json").write_text(data,encoding="utf8")
    for movie in result.values():
        print(movie["file"], movie["frames"], "frames", movie["captions"], "captions", movie["sha256"])

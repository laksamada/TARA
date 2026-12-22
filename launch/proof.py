"""Turn captured Chromium frames into a captioned, 30 fps browser walkthrough with an original score."""
import argparse
import hashlib
import json
import math
import subprocess
import textwrap
from pathlib import Path

import numpy as np

from cues import HERE, code
from export import optional_subtitles
from mix import FF, gain, measure, write
from score import SR, score
from verify import execute


def soundtrack(folder, data, seconds):
    end = seconds-2.62
    music = score(math.ceil(seconds), end, round(end/2.25))
    music *= gain(-6.4)
    gen = np.random.default_rng(909)
    t = np.arange(round(.060*SR))/SR
    for stamp in data["clicks"]:
        start = round(stamp*SR)
        wave = (.22*gen.standard_normal(len(t))+np.sin(t*(10200+gen.normal()*210))*np.exp(-95*t)
                +.46*np.sin(t*4230))*np.exp(-145*t)*(1-np.exp(-2500*t))
        music[start:start+len(t)] += wave[:,None]*.17
    n = round(seconds*SR)
    music = music[:n]
    music[-SR:] *= np.linspace(1,0,SR)[:,None]
    temp = folder/"sound.wav"
    write(music,temp)
    volume = min(-20.0-measure(temp)["input_i"], -2.35-20*np.log10(np.abs(music).max()))
    write(music*gain(volume),temp)
    return temp


def captions(data, seconds):
    out = []
    for i, (start, text) in enumerate(data["captions"]):
        stop = data["captions"][i+1][0]-.16 if i+1<len(data["captions"]) else seconds-.24
        stop = min(stop, start+4.4)
        assert stop > start+1.45
        out.extend([str(i+1), code(start,True)+" --> "+code(stop,True)])
        out.extend(textwrap.wrap(text,39))
        out.append("")
    path = HERE/"captions/TARA-Portal.srt"
    path.write_text("\n".join(out)+"\n",encoding="utf-8")
    return path


def main(folder):
    data = json.loads((folder/"take.json").read_text(encoding="utf-8"))
    dest = HERE/"TARA-Portal.mp4"
    work = folder/dest.name
    duration = math.floor(data["duration"]*30)/30
    cap = captions(data,duration)
    pcm = soundtrack(folder,data,duration)
    subprocess.run([FF,"-loglevel","error","-y","-f","concat","-safe","0","-i",str(folder/"frames.txt"),
        "-i",str(pcm),"-i",str(cap),"-map","0:v","-map","1:a","-map","2:s",
        "-vf","fps=30,scale=1920:1080:in_range=full:out_range=tv:flags=lanczos,format=yuv420p",
        "-t",str(duration),"-c:v","libx264","-crf","14","-threads","8","-preset","fast",
        "-c:a","aac","-b:a","192k","-c:s","mov_text","-movflags","+faststart",
        "-metadata:s:s:0","language=ind","-metadata","title=Tara | Pemeriksaan lokal di Chromium",
        "-metadata","comment=Local test session with a simulated developer approval.",str(work)],check=True)
    optional_subtitles(work)
    streams = json.loads(execute("ffprobe","-show_streams","-of","json",work))["streams"]
    v,a,s = streams
    assert (v["width"],v["height"],v["avg_frame_rate"])==(1920,1080,"30/1")
    assert abs(float(v["duration"])-duration)<.08 and abs(float(a["duration"])-duration)<.08
    assert not s["disposition"]["default"] and (v["codec_name"],s["codec_name"])==("h264","mov_text")
    execute("ffmpeg","-xerror","-i",work,"-map","0:v","-map","0:a","-f","null","-")
    text=execute("ffmpeg","-i",work,"-map","0:s:0","-f","srt","-").strip()
    assert text == cap.read_text(encoding="utf-8").strip()
    metrics = measure(work)
    assert metrics["input_tp"]<-.7
    receipt=dict(**data["proof"],duration=float(v["duration"]), frames=int(v["nb_frames"]),
                 fps=30, recorded_frames=data["frames"], captions=len(data["captions"]), sound=metrics,
                 sha256=hashlib.sha256(work.read_bytes()).hexdigest(), bytes=work.stat().st_size)
    dest.write_bytes(work.read_bytes())
    (HERE.parent/"reports/tara-portal-video.json").write_text(json.dumps(receipt, ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(dest,receipt["duration"], "seconds",receipt["frames"],"frames", metrics)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    main(parser.parse_args().folder.resolve())

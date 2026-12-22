"""Move only certified renders and the redacted Sela takes into the playback project."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
SOURCE=ROOT/".local"
ASSETS=HERE/"assets"
SEQUENCES={"kraft":150,"ultra":150,"aruna":144,"tirta":144}
SHOTS=("orders","lag","lag-empty","lag-send","lag-sent","lag-reply","lag-end",
       "defect","defect-reply","result")


def webp(name):
    source=SOURCE/"shots"/name
    dest=ASSETS/name
    expected=SEQUENCES[name]
    metrics=json.loads((source/"tracking.json").read_text("utf8"))
    assert metrics["frames"]==expected and metrics["min_margin"]>.005
    encoder=shutil.which("ffmpeg") or str(SOURCE/"bin"/"ffmpeg.exe")
    # Encode separately so a few additional re-rendered frames need no long transcode.
    dest.mkdir(exist_ok=True,parents=True)
    def encode(i):
        frame=source/f"{i:04d}.png"
        path=dest/f"{i:04d}.webp"
        if path.is_file() and path.stat().st_mtime>frame.stat().st_mtime and path.stat().st_size:
            return
        subprocess.run([encoder,"-v","error","-y","-i",str(frame),"-vf","format=bgra","-frames:v","1",
                        "-c:v","libwebp","-quality","93","-compression_level","4",str(path)],check=True)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(encode,range(1,expected+1)))
    shutil.copyfile(source/"tracking.json",dest/"tracking.json")
    print(name,expected,"frames",flush=True)


def art():
    path=ROOT/"storefront/lib/tara-art.mjs"
    body=path.read_text(encoding="utf8").replace("export ","")
    (ASSETS/"tara.js").write_text("(()=>{\n"+body+"\nwindow.Tara={drawTara,duration}\n})()\n",encoding="utf8")


def footage():
    for lang in ("en","id"):
        source=SOURCE/"sela-footage"/lang
        dest=ASSETS/lang
        dest.mkdir(exist_ok=True,parents=True)
        for shot in SHOTS:
            shutil.copyfile(source/(shot+".png"),dest/(shot+".png"))
        mapping=json.loads((source/"shots.json").read_text("utf8"))
        boxes={k:mapping[k] for k in SHOTS}
        (dest/"boxes.json").write_text(json.dumps(boxes,indent=1))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("sources",nargs="+",choices=[*SEQUENCES,"footage","art"])
    args=parser.parse_args()
    for s in args.sources:
        if s=="art": art()
        elif s=="footage": footage()
        else: webp(s)

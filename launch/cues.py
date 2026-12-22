"""Word-accurate cuts, captions and data provenance for the two Tara performances."""
import json
import math
import re
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEAD = .22
SPEED = {"id":1.075, "en":1.05}
SCENES = ("hello","pair","trace","one","comma","city","cells","test","pass","allow","next","done",
          "other","saved","code","read","developer","open","mark")
WORDS = {
    "id": dict(question=.8, second=3.20, bandung=10.16, split=12.56, click=28.16, error=28.88, stored=31.52,
               bug=34.32, wrong=35.62, review=37.56, release=20.84, send=40.32, reproduce=42.4),
    "en": dict(question=.72, second=3.44, bandung=9.92, split=11.92, click=24.56, error=25.6, stored=27.68,
               bug=29.28, wrong=30.16, review=32.05, release=19, send=34.24, reproduce=36.80)
}


def code(t, srt):
    s, ms = divmod(round(1000*t), 1000)
    return f"00:{s//60:02d}:{s%60:02d}" + ("," if srt else ".") + f"{ms:03d}"


def cues(lang, save=False):
    doc = json.loads((HERE/f"voice/{lang}.json").read_text(encoding="utf8"))
    a = doc["alignment"]
    script = "".join(a["characters"])
    assert doc["text"].strip() == script.strip()
    starts, ends = a["character_start_times_seconds"], a["character_end_times_seconds"]
    lines = list(re.finditer(r"[^\n]+",script))
    assert len(lines)==len(SCENES)
    def time(value):
        return round(value/SPEED[lang]+LEAD, 3)
    stages = {k:time(starts[l.start()]) for k,l in zip(SCENES,lines)}
    stages.update({k:time(v) for k,v in WORDS[lang].items()})
    stages["duration"] = math.ceil(stages["mark"]+2.24)
    if not save:
        return stages
    folder = HERE/"captions"
    folder.mkdir(exist_ok=True)
    for srt in [True, False]:
        out = [] if srt else ["WEBVTT\n"]
        for i,line in enumerate(lines):
            start = time(starts[line.start()])
            after = time(starts[lines[i+1].start()])-.033 if i+1<len(lines) else stages["duration"]-.3
            end = min(after,time(ends[line.end()-1])+.22)
            if srt:
                out.append(str(i+1))
            out.append(f"{code(start,srt)} --> {code(end,srt)}")
            out.extend(textwrap.wrap(line.group(),width=40,break_long_words=False))
            out.append("")
        ext = "srt" if srt else "vtt"
        (folder/f"TARA-{lang.upper()}.{ext}").write_text("\n".join(out)+"\n",encoding="utf8")
    return stages


TOTAL = {k:cues(k)["duration"] for k in SPEED}


def evidence():
    path = HERE.parent/"reports/tara-railway.json"
    doc = json.loads(path.read_text(encoding="utf8"))
    a,b,invalid,issue,unconnected = doc["reports"]
    assert a["problem_id"] == b["problem_id"] and a["verified"] and b["verified"]
    assert doc["shared_activations"] == 1 and len({f["digest"] for f in doc["exports"]}) == 2
    assert {f["rows"] for f in doc["exports"]} == {7}
    assert issue["status"] == "developer" and not issue["verified"] and len(issue["handoff"]) == 4
    def step(item, kind):
        return next(s for s in item["steps"] if s["kind"] == kind)
    proof = step(a,"verify")["snippet"].splitlines()
    assert any("6 uji regresi" in s["detail"] for s in a["steps"])
    assert 'Jakarta, Bandung' in proof[0] and '"Jakarta, Bandung"' in proof[1]
    assert "SAVED" in step(issue, "query")["detail"] and "request_id" in step(issue, "query")["snippet"]
    spot = step(issue,"code")
    exp = step(a,"code")
    return dict(reports=[a["id"],b["id"]], problem=a["problem_id"], exportLine=exp["highlight"],
                file=spot["file"], line=spot["highlight"], source=spot["snippet"].splitlines()[spot["highlight"]-spot["line"]].strip(),
                query=step(issue,"query")["snippet"], error=step(issue,"log")["snippet"], issue=issue["id"])


if __name__ == "__main__":
    data = {lang:cues(lang,True) for lang in SPEED}
    (HERE/"assets/cues.js").write_text("window.cues="+json.dumps(data,indent=2)+"\nwindow.proof="+json.dumps(evidence(),indent=2)+"\n",encoding="utf8")
    print(json.dumps(data))

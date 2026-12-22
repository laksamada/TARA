"""Align picture cues and optional subtitles to each recorded performance."""
import json
import re
import textwrap
from pathlib import Path

HERE=Path(__file__).resolve().parent
LEAD=.20
TOTAL={"id":39,"en":33}
SCENES=("open","orders","question","hello","shop","write","compare","first","refresh","done","second","bug","handoff","mark")
DETAILS={
    "id":{"shipped":1.12,"still":3.84,"same":5.64,"tara":7,"tell":8.96,"send":12.37,
          "screen":14.08,"truck":14.96,"delay":17.52,"sync":21.12,"close":24.72,"fault":28.8,"team":33.36},
    "en":{"shipped":.88,"still":3.44,"same":4.88,"tara":6.48,"tell":8.32,"send":11.32,
          "screen":12.48,"truck":13.2,"delay":15.44,"sync":18.16,"close":21,"fault":25.36,"team":27.68}
}


def code(t, srt):
    s,ms=divmod(round(1000*t),1000)
    return f"00:{s//60:02d}:{s%60:02d}"+("," if srt else ".")+f"{ms:03d}"


def cues(lang, write=False):
    doc=json.loads((HERE/f"voice/{lang}.json").read_text(encoding="utf8"))
    a=doc["alignment"]
    script="".join(a["characters"])
    assert doc["text"].strip()==script.strip()
    starts,ends=a['character_start_times_seconds'],a['character_end_times_seconds']
    lines=list(re.finditer(r"[^\n]+",script))
    assert len(lines)==len(SCENES)
    stages={k:round(starts[l.start()]+LEAD,3) for k,l in zip(SCENES,lines)}
    stages.update({k:v+LEAD for k,v in DETAILS[lang].items()})
    stages["duration"]=TOTAL[lang]
    if not write:
        return stages
    for srt in [True,False]:
        folder=HERE/"captions"
        folder.mkdir(exist_ok=True)
        lines_out=[] if srt else ["WEBVTT\n"]
        for i,line in enumerate(lines):
            start=starts[line.start()]+LEAD
            after=starts[lines[i+1].start()]+LEAD-.045 if i+1<len(lines) else TOTAL[lang]-.46
            end=min(after,ends[line.end()-1]+LEAD+.24)
            if srt:
                lines_out.append(str(i+1))
            lines_out.append(f"{code(start,srt)} --> {code(end,srt)}")
            lines_out.extend(textwrap.wrap(line.group(),width=38,break_long_words=False))
            lines_out.append("")
        ext="srt" if srt else "vtt"
        (folder/f"TARA-{lang.upper()}.{ext}").write_text("\n".join(lines_out)+"\n",encoding="utf8")
    return stages


if __name__=="__main__":
    spec={lang:cues(lang,True) for lang in TOTAL}
    (HERE/"assets/cues.js").write_text("window.cues="+json.dumps(spec,indent=2)+"\n",encoding="utf8")

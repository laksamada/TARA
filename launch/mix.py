"""Mix an original instrumental, close foley and timed narration."""
import argparse
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
from scipy.ndimage import maximum_filter1d, uniform_filter1d
from scipy.signal import butter, sosfilt, resample_poly

from cues import HERE, LEAD, SPEED, cues
from score import score

RATE=48000
FX=Path.home()/".codex/skills/media-use/audio/assets/sfx"
WORK=HERE.parent/".local/launch-mix"
BIN=HERE.parent/".local/bin"
FF=shutil.which("ffmpeg") or str(BIN/"ffmpeg.exe")


def load(path):
    return np.frombuffer(subprocess.check_output([
        FF,"-v","error","-i",str(path),"-f","f32le","-ar",str(RATE),"-ac","2","-"
    ]),dtype="<f4").reshape(-1,2).astype(np.float64)


def gain(db): return np.power(10,db/20)


def tone(samples,f,btype="lowpass"):
    return sosfilt(butter(2,f,fs=RATE,output="sos",btype=btype),samples,axis=0)


def env(time,knots):
    points=np.asarray(knots)
    return np.interp(time,points[:,0],points[:,1])[:,None]


def ramp(length,a=.012,d=.025):
    t=np.arange(length)/RATE
    return env(t,[(0,0),(a,1),(length/RATE-d,1),(length/RATE,0)])


def add(track,samples,at):
    start=round(at*RATE)
    stop=min(start+len(samples),len(track))
    if stop>max(start,0):
        track[max(start,0):stop]+=samples[max(0,-start):stop-start]


def measure(path):
    c=subprocess.run([FF,"-hide_banner","-nostats","-i",str(path),"-af",
                      "loudnorm=I=-15:TP=-1.65:LRA=7:print_format=json","-f","null","-"],
                      capture_output=True,text=True,check=True)
    stats=c.stderr.split("[Parsed_loudnorm")[-1]
    data,_=json.JSONDecoder().raw_decode(stats[stats.index("{"):])
    return {k:float(v) for k,v in data.items() if k.startswith("input_")}


def write(samples,path):
    subprocess.run([FF,"-loglevel","error","-y","-f","f32le","-ar",str(RATE),"-ac","2","-i","-",
                    "-c:a","pcm_s24le",str(path)],input=samples.astype("<f4").tobytes(),check=True)


def render(lang):
    b=cues(lang)
    total=b["duration"]
    clock=np.arange(RATE*total)/RATE
    base=np.zeros((len(clock),2))
    vox=base.copy()
    path=HERE/f"voice/{lang}.mp3"
    raw=np.frombuffer(subprocess.check_output([
        FF,"-v","error","-i",str(path),"-af",f"atempo={SPEED[lang]}",
        "-f","f32le","-ar",str(RATE),"-ac","2","-"
    ]),dtype="<f4").reshape(-1,2).astype(np.float64)
    clean=tone(raw,78,"highpass")
    clean*=.088/np.sqrt(np.mean(clean**2))
    env_voice=uniform_filter1d(np.abs(clean).max(axis=1)**2,RATE//11)**.5
    moving=uniform_filter1d(maximum_filter1d(env_voice,RATE//21),RATE//10)
    voice=clean*np.minimum(1,(.107/np.maximum(moving,.001))**.45)[:,None]
    add(vox,voice,LEAD)
    side=uniform_filter1d(np.abs(vox).max(axis=1),round(.035*RATE))
    side=maximum_filter1d(np.clip(side/.044,0,1),round(RATE*.29))
    side=uniform_filter1d(side,round(.154*RATE))[:,None]
    end=b["mark"]
    music=score(total,end,20 if lang=="id" else 18)
    lower=tone(music,705)
    air=tone(music,14900)-lower
    mute=env(clock,[(0,.98),(b["one"]-.3,.95),(b["comma"]-.39,.12),(b["comma"]+.28,.16),
            (b["city"]-.18,.95),(b["test"],.87),(b["pass"],1.1),(b["other"]-.10,1.04),
            (b["error"]-.12,.32),(b["saved"]+.09,.48),(b["stored"],.83),
            (b["wrong"],.72),(b["developer"],1.01),(end-.34,.56),(end-.045,.26),(end+.05,1)])
    level=env(clock,[(0,1.16),(.55,.94),(b["trace"],.92),(b["one"],1),
            (b["comma"]-.24,.62),(b["city"]-.49,.61),(b["city"],1),(b["pass"],1.13),
            (b["allow"],.99),(b["error"]-.24,.85),(b["error"]+.05,.41),(b["saved"],.62),
            (b["stored"],1),(b["code"],.89),(end-.47,1),(end-.13,.16),(end+.024,1.24),
            (total-1.44,1.21),(total-.31,.4),(total-.045,0)])
    bed=(lower+.94*air*mute)*level*gain(-8.55-5.1*side)
    effects=base.copy()
    markers=[]
    def fx(source,stamp,db,offset,length,speed=1,pan=0,fade=.034,reverse=False):
        sample=load(FX/(source+".mp3"))[round(offset*RATE):round((offset+length)*RATE)]
        if reverse: sample=sample[::-1]
        if speed!=1: sample=resample_poly(sample,100,round(speed*100),axis=0)
        sample*=ramp(len(sample),.0014,min(len(sample)/RATE*.55,fade))
        sample*=gain(db)/np.max(np.abs(sample))
        sample*=np.sqrt(np.array([1-pan,1+pan]))
        add(effects,sample,stamp+1/60)
        markers.append([source,round(stamp+1/60,4),round(db,2)])
    fx("key-press",.016,-22,.066,.154,1.24)
    fx("whoosh-short",b["question"]-.334,-24,.07,.41,1.05,.14)
    fx("click-soft",b["question"]+.428,-21,.055,.212,1.28,-.23)
    fx("whoosh-short",b["pair"]-.334,-23.1,.105,.36,.93,-.18)
    for j,k in enumerate(["pair","second"]):
        fx("pop",b[k]-.036,-18.2,.11,.28,1.04+.25*j,.23*j-.15)
    fx("whoosh-short",b["trace"]-.24,-22,.116,.402,.92,.31)
    for j in range(2):
        fx("key-press",b["trace"]+.408+.122*j,-25,.063,.135,.9+.26*j,pan=.2+.11*j)
    fx("whoosh-short",b["one"]-.401,-23,.088,.437,1.014,-.12)
    fx("click",b["one"]-.063,-21,.069,.21,1.0)
    fx("impact-bass-1",b["comma"]-.251,-21,.06,.69,1.24,0,.16)
    fx("whoosh-short",b["comma"]-.54,-20.4,.086,.43,.86)
    fx("pop",b["city"]-.198,-20.4,.117,.28,.98,-.33)
    fx("pop",b["bandung"]-.265,-21.3,.117,.28,1.14,.33)
    fx("whoosh-short",b["cells"]-.265,-25,.11,.38,.756,-.21)
    fx("key-press",b["split"]+.058,-20,.064,.163,.936)
    fx("key-press",b["split"]+.198,-21,.064,.163,.812,.28)
    fx("click-soft",b["test"]-.31,-20,.069,.209,.961,-.42)
    fx("click-soft",b["test"]-.26,-20,.069,.209,1.271,.36)
    fx("whoosh-short",b["test"]-.026,-23,.096,.39,.86,.11)
    fx("pop",b["test"]+.481,-21,.109,.23,1.28)
    for i,offset in enumerate([.083,.246,.373,.518,.657,.79]):
        fx("key-press",b["pass"]-.39+offset,-25+i*.62,.064,.13,.82+i*.176,(i-2.5)*.14)
    fx("whoosh-short",b["allow"]-.365,-24.9,.101,.485,.83,.18)
    fx("chime",b["allow"]-.092,-25.0,.073,.65,1.03,.08,.24)
    for i in range(2):
        fx("pop",b["release"]+.107+.105*i,-23.3,.125,.225,1.16+i*.214,.49*(-1)**i)
    fx("whoosh-short",b["next"]-.423,-21.8,.077,.45,1.04,.31)
    fx("whoosh-short",b["done"]-.279,-20.4,.085,.356,.99,.24)
    fx("click",b["done"]+.124,-20,.069,.221,1.16,.27)
    fx("whoosh-short",b["other"]-.491,-23,.064,.389,.786,-.22)
    fx("click",b["click"]-.076,-14.5,.06,.21,1.01,.26)
    fx("glitch-3",b["error"]-.145,-23.7,.239,.271,1.16,.035)
    fx("impact-bass-1",b["error"]-.235,-21,.048,.61,.94,0,.22)
    fx("typing",b["saved"]-.331,-21,.48,.96,1.04,-.17,.15)
    fx("click-soft",b["stored"]-.13,-17,.067,.213,1.1,-.13)
    fx("whoosh-short",b["code"]-.415,-24,.079,.429,1.1,.215)
    fx("key-press",b["wrong"]-.432,-19.3,.069,.174,.9,.15)
    fx("key-press",b["read"]-.196,-17.5,.066,.213,.756,0)
    fx("click",b["read"]-.116,-18,.067,.235,.92,.092)
    fx("whoosh-short",b["developer"]-.512,-22.5,.087,.484,.72,.34)
    fx("click-soft",b["send"]+.232,-20,.056,.221,1.22,.38)
    fx("pop",b["reproduce"]-.53,-21.3,.11,.215,1.37,-.28)
    fx("key-press",b["open"]-.28,-19,.068,.165,1.06)
    fx("whoosh-cinematic",end-.803,-20.9,1.77,1.87,1.05,0,.49)
    fx("impact-bass-1",end-.009,-24.5,.053,.72,1.34,0,.28)
    mix=vox+bed+effects
    tmp=WORK/(lang+".wav")
    write(mix,tmp)
    before=measure(tmp)
    target=-15.25
    result=mix*gain(target-before["input_i"])
    # A lookahead peak stage keeps the few stressed syllables below the AAC ceiling.
    peak=maximum_filter1d(np.abs(result).max(axis=1),round(RATE*.012))
    g=np.minimum(1,gain(-1.98)/np.maximum(peak,.00003))
    result*=uniform_filter1d(g,round(RATE*.006))[:,None]
    dest=HERE/"mix"/(lang+".wav")
    write(result,dest)
    evidence=measure(dest)
    print(lang,evidence)
    (WORK/(lang+".json")).write_text(json.dumps({"levels":evidence,"cues":markers},indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("language",choices=("en","id","both"),default="both",nargs="?")
    args=p.parse_args()
    WORK.mkdir(exist_ok=True,parents=True)
    (HERE/"mix").mkdir(exist_ok=True)
    for lang in ("en","id") if args.language=="both" else [args.language]:
        render(lang)

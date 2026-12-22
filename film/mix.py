"""Edit licensed music and physical cues around the two ElevenLabs performances."""
import argparse
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
from scipy.ndimage import maximum_filter1d, uniform_filter1d
from scipy.signal import butter, sosfilt, resample_poly

from cues import HERE, LEAD, cues

RATE=48000
FX=Path.home()/".codex/skills/media-use/audio/assets/sfx"
WORK=HERE.parent/".local/mix"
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
    raw=load(HERE/f"voice/{lang}.mp3")
    clean=tone(raw,78,"highpass")
    clean*=.088/np.sqrt(np.mean(clean**2))
    env_voice=uniform_filter1d(np.abs(clean).max(axis=1)**2,RATE//11)**.5
    moving=uniform_filter1d(maximum_filter1d(env_voice,RATE//21),RATE//10)
    voice=clean*np.minimum(1,(.107/np.maximum(moving,.001))**.45)[:,None]
    add(vox,voice,LEAD)
    side=uniform_filter1d(np.abs(vox).max(axis=1),round(.035*RATE))
    side=maximum_filter1d(np.clip(side/.044,0,1),round(RATE*.29))
    side=uniform_filter1d(side,round(.154*RATE))[:,None]
    music=load(HERE/"assets/south-line-shuffle.m4a")
    # Cut to the melodic break on the last delivery. Return to the downbeat for the sign-off.
    beat=60/130
    end=b["mark"]-.01
    intro=end-16*beat
    bed=music[:len(clock)].copy()
    src=round(64*beat*RATE)
    target=round(intro*RATE)
    count=len(clock)-target
    crossover=round(.040*RATE)
    replacement=music[src:src+count].copy()
    replacement[:crossover]=replacement[:crossover]*np.linspace(0,1,crossover)[:,None]+bed[target:target+crossover]*np.linspace(1,0,crossover)[:,None]
    bed[target:]=replacement
    # A lighter upper register leaves consonants intelligible in both languages.
    dark=tone(bed,670)
    bed=dark+.683*(tone(bed,13900)-dark)
    first=b["hello"]; reveal=b["tara"]; bug=b["fault"]
    bright=env(clock,[(0,.86),(b["question"]-.284,.96),(b["question"]-.066,.23),
                     (first-.14,.18),(reveal-.255,1),(b["write"]-.3,.99),
                     (b["write"],.54),(b["send"]-.18,.68),(b["send"]+.09,1),
                     (bug-.42,.98),(bug-.1,.12),(bug+.28,.18),(b["handoff"]+.14,.89),
                     (end-.38,.9),(end-.086,.25),(end+.1,1)])
    bed=bed*bright+dark*(1-bright)*.56
    level=env(clock,[(0,1.14),(.524,1),(b["question"]-.24,1),(b["question"]+.012,.57),
                     (first-.056,.56),(reveal-.266,1.05),(reveal+.76,.94),
                     (b["close"]-.42,.99),(b["close"]+.17,1.09),(bug-.24,1),(bug,.32),
                     (b["handoff"]-.15,.61),(b["handoff"]+.26,1),
                     (end-.29,.92),(end-.03,.15),(end+.143,1.09),(total-.98,1.16),
                     (total-.48,.73),(total-.138,.04),(total,0)])
    bed*=level*gain(-9.8-4.6*side)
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
    fx("whoosh-short",-.024,-17,.108,.378,.81,.18)
    fx("pop",.401,-23,.107,.251,1.33,.12)
    fx("whoosh-short",b["orders"]-.24,-22,.078,.34,.85,-.14)
    fx("key-press",b["still"]-.102,-20,.066,.185,1.0,-.22)
    fx("key-press",b["still"]+.061,-22,.066,.156,1.27,.22)
    for j in range(4):
        fx("key-press",first-.036+j*.058,-24+j*.83,.066,.125,.72+j*.19,pan=(j-1.5)*.136)
    fx("pop",first+.213,-17.9,.113,.38,.85)
    fx("click-soft",b["tell"]-.12,-17,.045,.244,.97,.12)
    at=b["write"]
    fx("typing",at+.01,-19.6,.433,.941,1.074,-.21)
    fx("typing",at+.906,-20,.58,.582,1.12,.14)
    fx("click",b["send"],-15,.046,.238,1.18,.26)
    fx("whoosh-short",b["send"]+.072,-24,.063,.385,1.185,.35)
    fx("pop",b["compare"]+.46,-24.6,.11,.29,.84,-.34)
    fx("pop",b["compare"]+.996,-24.8,.11,.29,1.15,.34)
    fx("whoosh-short",b["first"]-.177,-21,.074,.427,.734,-.2)
    fx("whoosh-short",b["sync"]+.095,-24,.089,.35,1.49,.04)
    fx("key-press",b["sync"]+.642,-20,.067,.11,1.3,-.08)
    fx("pop",b["done"]+.426,-20,.11,.325,1.07,.28)
    fx("whoosh-short",b["second"]-.15,-22.4,.102,.398,1.08,.28)
    fx("glitch-3",bug-.096,-22,.229,.192,1.1,.09)
    fx("key-press",b["handoff"]+.037,-21,.065,.263,.78,.18)
    fx("whoosh-short",min(b["mark"]-.836,b["team"]-.149)-.027,-21,.083,.306,1.01,.2)
    fx("whoosh-cinematic",end-.728,-20.8,1.73,1.84,1.05,0,.43)
    fx("impact-bass-1",end,-23,.043,.58,1.47,0,.31)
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

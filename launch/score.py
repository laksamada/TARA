"""Original instrumental underscore. Timing, notes and percussive layers are synthesized here."""
import numpy as np
from scipy.signal import butter, sosfilt

SR = 48000
tau = 2*np.pi


def clock(seconds):
    return np.arange(round(seconds*SR))/SR


def band(y, lo, hi):
    return sosfilt(butter(2,[lo,hi],btype="bandpass",fs=SR,output="sos"),y,axis=0)


def hz(note):
    return 440*2**((note-69)/12)


def note_envelope(t, sustain, attack, release, fall):
    return (1-np.exp(-t/attack))*np.exp(-t/fall)*np.exp(-np.maximum(t-sustain,0)/release)


def percussion(name, gen):
    t = clock(.6)
    n = gen.standard_normal
    if name == "kick":
        phase = tau * (50*t + 3.5*(1-np.exp(-t*54)) + .24*(1-np.exp(-t*581)))
        y = np.tanh(1.69*np.sin(phase)*np.exp(-14*t))
        y += .21*band(n(t.shape),1200,5800)*np.exp(-268*t)
    if name == "clap":
        y = np.zeros_like(t)
        for i,(offset,length) in enumerate([(0,.005),(.009,.005),(.016,.004),(.022,.039),(.036,.095)]):
            noise = band(n(t.shape),1020+i*120,7300-i*500)
            y += noise*(t>offset)*np.exp(-np.maximum(0,t-offset)/length)*(.26 if i==4 else 1)
        y += .4*np.sin(tau*(182*t+.23*(1-np.exp(-t*101))))*np.exp(-t*29)
    if name in {"hat","open","ghost"}:
        y = band(n(t.shape),6880,16500)
        y += .3*band(n(t.shape),3680,15000)
        y *= np.exp(-t/{"hat":.021,"open":.072,"ghost":.009}[name])
    if name == "rim":
        y = (np.sin(tau*457*t)+.47*np.sin(tau*1271*t))*np.exp(-43*t)
        y += band(n(t.shape),2400,10000)*np.exp(-207*t)
    return y*(1-np.exp(-t*4200))


def bass(note, length, gen, slide=0):
    t = clock(length+.26)
    f = hz(note)
    phase = tau*(f*t+.095*(1-np.exp(-94*t))+.001*(hz(note+slide)-f)*32*(1-np.exp(-t/.032)))
    env = note_envelope(t,length,.0021,.026,.39)
    y = np.sin(phase)+.37*np.sin(2*phase+.22)+.18*np.sin(3*phase-.2)
    y += (np.sin(phase*5)*.35+np.sin(phase*7)*.13)*np.exp(-19*t)
    y += .16*band(gen.standard_normal(t.shape),404,3300)*np.exp(-t*104)
    return np.tanh(y*1.32)*env


def pluck(note, length, gen, electric=False):
    t = clock(length+.28)
    f = hz(note+gen.normal(0,.013))
    phase = tau*(f*t + .03*(1-np.exp(-t*54)))
    if electric:
        y = np.sin(phase+.78*np.sin(phase*2.995)*np.exp(-11*t))
        y += .18*np.sin(phase*2.01+.2)+.28*np.sin(phase*1.003)
        y *= note_envelope(t,length,.004,.055,1.09)
    else:
        y = np.zeros_like(t)
        for i in range(1,14):
            loud = np.sin(i*.74)*np.sin(i*1.25)*i**(-.55)
            y += loud*np.sin(i*(1+i*i*.000015)*phase)*np.exp(-t*(2+1.77*i))
        noise = band(gen.standard_normal(t.shape),980,7000)
        y += .4*noise*np.exp(-t*112)
        y *= note_envelope(t,length,.0012,.011,.49)
        y = band(y,280,7200)
    return y


def score(duration, mark_time, bars):
    gen = np.random.default_rng(8393)
    out = np.zeros((SR*duration,2))
    inst = np.zeros_like(out)
    beat = mark_time/(bars*4)
    def play(bus,at,wave,amplitude,pan=0):
        i = round(at*SR)
        if i>=len(bus):
            return
        peak = np.max(np.abs(wave))
        source = wave[max(-i,0):min(len(wave),len(bus)-i)]
        bus[max(i,0):max(i,0)+len(source)] += (source*amplitude/max(.001,peak))[:,None]*np.sqrt([1-pan,1+pan])
    def chord(at, notes, sustain, strength, panning, electric=False):
        for i,note in enumerate(notes):
            delay = .003 if electric else .0068
            play(inst,at+delay*i,pluck(note,sustain,gen,electric),strength*(.79+.26*gen.random()),panning+.036*i)
    # Dm9 / G13 / Cmaj9 / A7
    roots = [38,31,36,33]
    chords = [[53,60,64,69], [53,59,64,69], [52,59,62,67], [52,55,61,69]]
    drums = {name:percussion(name,gen) for name in ["kick","clap","rim","hat","open","ghost"]}
    for bar in range(bars):
        start = bar*beat*4
        n = bar%4
        root = roots[n]
        voicing = chords[n]
        thin = bar in {3,bars-7,bars-3}
        def at(step):
            return start+beat*(step/4+.017*(step%2))+gen.normal(0,.002)
        for step in range(16):
            if thin and step>=10:
                continue
            x = at(step)
            if step in (0,8) or (step==6 and n!=2) or (step==14 and n==2):
                play(out,x,drums["kick"],.87 if step in (0,8) else .655)
            if step in (4,12):
                play(out,x+.009,drums["clap"],.57,-.04)
            if step in (3,10) and bar%2:
                play(out,x+.002,drums["rim"],.134 if step==10 else .086,.47)
            if step%2==0:
                play(out,x,drums["open" if step==14 and bar%2 else "hat"],.162 if step%4==2 else .109,.25)
            elif step in (5,7,9,15) and not thin:
                play(out,x+.011,drums["ghost"],.089,-.44)
        rhythm = [(0,0,2.3),(3,12,.67),(5,0,.85),(6,7,1.42),(8,12,1.5),(11,7,.7),(14,0,1)]
        if n in (1,3):
            rhythm = [(0,0,1.6),(2,0,.78),(5,10,2),(8,0,1.27),(10,7,.75),(12,12,.78),(14,7,1)]
        if n==3:
            rhythm[-1] = (14,4,1.21)
        for step,interval,ticks in rhythm:
            if thin and step>=9:
                continue
            wave = bass(root+interval,ticks*beat/4,gen,-2 if step in {5,14} else 0)
            play(inst,at(step)+.005,wave,.395 if interval==0 else .283)
        if not thin:
            strums = [(2,.36),(5,.24),(7,.36),(10,.48),(13,.25)] if n%2==0 else [(2,.54),(6,.23),(9,.21),(11,.37),(14,.32)]
            for step,d in strums:
                chord(at(step),voicing,d*beat*.52,.084 if d>.3 else .051,-.39)
        chord(at(0)+.017,voicing,.76*beat,.046,.26,True)
        if n in (1,2):
            chord(at(11),voicing[1:],1.22*beat,.036,.36,True)
        if n==3 and not thin:
            for i,key in enumerate([81,79,76,73]):
                play(inst,at(12+i),pluck(key,.10,gen,True),.054,.3)
    # A short major-sixth cadence at the wink.
    play(out,mark_time,drums["kick"],.74)
    play(inst,mark_time,bass(36,.81,gen),.36)
    chord(mark_time,[52,59,62,67],.82,.096,-.32,True)
    for i,key in enumerate([72,76,81,79]):
        play(inst,mark_time+i*beat*.33,pluck(key,.48,gen,True),.088,.35)
    out += inst
    for delay,level in ((.042,.092),(.075,.047),(beat*.75,.089),(beat*1.5,.041)):
        n = round(delay*SR)
        out[n:] += inst[:-n,::-1]*level
    return np.tanh(out*1.18)*.80

if __name__=="__main__":
    from scipy.io.wavfile import write
    from cues import HERE
    write(HERE.parent/".local/score-preview.wav", SR, score(18,16.88,8).astype(np.float32))

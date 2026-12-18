"""Render an original procedural stereo underscore, section cues, speech mix and SRT."""
import numpy as np, math, json, soundfile as sf, pyloudnorm as pyln
from pathlib import Path
from scipy.signal import butter,sosfilt
from scipy.ndimage import maximum_filter1d,gaussian_filter1d
L=json.loads(Path('timeline.json').read_text(encoding='utf8'))
sr=24000;dur=L[-1]['end'];n=math.ceil(dur*sr)
TAU=math.pi*2
rng=np.random.default_rng(3503)
vox=np.zeros(n,dtype='f')
bed=np.zeros((n,2),dtype='f');fx=bed.copy()
meter=pyln.Meter(sr)
def stamp(x):
    s=round(x*1000)
    return f'{s//3600000:02}:{s//60000%60:02}:{s//1000%60:02},{s%1000:03}'
subs=''
for i,e in enumerate(L):
    wave,r=sf.read(e['path'])
    assert r==sr
    t=e['start'];a=round(t*sr);b=a+len(wave)
    w=sosfilt(butter(2,115,btype='highpass',fs=sr,output='sos'),wave)
    w+=.13*sosfilt(butter(2,[1800,4800],btype='bandpass',fs=sr,output='sos'),w)
    w*=10**((-17.1-meter.integrated_loudness(w))/20)
    w=np.tanh(w/.80)*.80
    vox[a:b]=w
    subs+=f"{i+1}\n{stamp(t-.04)} --> {stamp(min(e['end']-.042,t+e['length']+.09))}\n{e['caption']}\n\n"
Path("pcb-route-lab.zh-CN.srt").write_text(subs,encoding='utf8')
def place(out,start,mono,g=.2,pan=0):
    a=round(start*sr);b=min(a+len(mono),n)
    if a<0 or b<=a:return
    out[a:b]+=mono[:b-a,None]*g*np.array([math.sqrt(1-pan),math.sqrt(1+pan)])
def note(f,d,style):
    t=np.arange(round(sr*d))/sr
    p=TAU*f*t
    if style=='pluck':
        x=(np.sin(p+.7*np.sin(2*p)*np.exp(-t*10))+.22*np.sin(2*p+.2))*np.exp(-t*6.7)
        x*=1-np.exp(-t*330)
    elif style=='pad':
        x=(np.sin(p*.998)+np.sin(p*1.002)+.25*np.sin(2*p))/2
        x*=np.sin(np.pi*t/d)**1.22
    elif style=='bass':
        x=(np.sin(p)+.19*np.sin(p*2)+.11*np.sin(p*3))*np.exp(-t*2.8)
        x*=1-np.exp(-t*68)
    elif style=='click':
        x=(np.sin(p)+.3*np.sin(1.496*p))*np.exp(-t*11)*(1-np.exp(-t*400))
    elif style=='kick':
        x=np.sin(TAU*(46*t+2.5*(1-np.exp(-46*t))))*np.exp(-t*13)*(1-np.exp(-t*300))
    elif style in ('hat','snap','rush'):
        x=sosfilt(butter(2,3900 if style=='hat' else 1100,btype='highpass',fs=sr,output='sos'),rng.normal(0,1,len(t)))
        if style=='snap':x=(x+.68*np.sin(p))*np.exp(-t*23)
        if style=='hat':x*=np.exp(-t*45)
        if style=='rush':x=sosfilt(butter(2,3800,fs=sr,output='sos'),x)*np.sin(np.pi*t/d)**3
    x[-100:]*=np.linspace(1,0,100)
    return x
def hz(v):return 440*2**((v-69)/12)
beat=60/103
series=[[38,53,57,60,64],[34,53,57,60,62],[41,53,57,60,67],[36,52,55,60,62]]
for bar in range(int(dur/(beat*4))+1):
    a=.13+bar*4*beat
    chord=series[bar%4]
    sparse=(a<8 or 55<a<65 or a>dur-13)
    for j,k in enumerate(chord[1:]):
        place(bed,a,note(hz(k),beat*4.8,'pad'),.091,(-1)**j*.40)
    for j in ([0,2.5] if sparse else [0,1.5,2.75]):
        place(bed,a+j*beat,note(hz(chord[0]),beat*1.6,'bass'),.34)
    if not sparse:
        for j in [0,2,3.5] if bar%4==3 else [0,2.5]:
            place(bed,a+j*beat,note(70,.38,'kick'),.40)
        for j in [1,3]:place(bed,a+j*beat+.016,note(196,.26,'snap'),.073,.11)
        for j in range(8):
            if j%2:place(bed,a+j*beat/2+.011,note(0,.12,'hat'),.052,-.2)
    melody=([4,3,2,3,1],[2,4,3,1,3],[3,1,4,3,2],[2,3,1,2,4])[bar%4]
    for j,k in enumerate(melody):
        if sparse and j not in (0,3):continue
        if bar%8==6 and j>1:continue
        t=a+[0,.75,1.5,2.5,3.25][j]*beat
        s=note(hz(chord[k]+(12 if bar%8>=4 else 0)),.91,'pluck')
        place(bed,t,s,.116 if not sparse else .09,(-1)**j*.33)
        place(bed,t+beat*.75,s,.022,(-1)**(1-j)*.7)
last=''
for e in L:
    if e['scene']!=last:
        a=e['start'];last=e['scene']
        place(fx,a-.32,note(0,.49,'rush'),.022,-.28)
        place(fx,a-.04,note(660,.28,'click'),.048,.23)
    if e['id'] in [0,1,4,7,14,28,36,41]:
        good=e['id']>1
        for j,nn in enumerate([69,76] if good else [67,63]):
            place(fx,e['start']+(1.2 if good else .65)+j*.13,note(hz(nn),.52,'click'),.052)
chunks=(n+239)//240
power=np.max(abs(np.pad(vox,(0,chunks*240-n))).reshape(chunks,240),axis=1)
mask=np.interp(np.arange(n)/240,np.arange(chunks),gaussian_filter1d(maximum_filter1d((power>.018).astype(float),24),10))
bed*=10**((-29.8-meter.integrated_loudness(bed))/20)
bed*=(1.0-.3*mask[:,None])
bed[-int(sr*1.48):]*=np.linspace(1,0,int(sr*1.48))[:,None]**1.45
bed[:4800]*=np.linspace(0,1,4800)[:,None]
mix=bed+fx+vox[:,None]
mix*=10**((-15.6-meter.integrated_loudness(mix))/20)
mix=np.tanh(mix/.96)*.96
print('Mix',len(mix)/sr,'s',meter.integrated_loudness(mix),'LUFS',20*np.log10(abs(mix).max()),'peak dB')
sf.write('master.wav',mix,sr,subtype='PCM_24')

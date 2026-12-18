"""Original Qwen3 TTS female narration, dialogue editing, stereo foley, and subtitles."""
from pathlib import Path
import numpy as np,json,math,sys,re,os,subprocess as sp
from scipy.signal import butter,sosfilt,resample_poly
from scipy.ndimage import maximum_filter1d,uniform_filter1d,gaussian_filter1d
import soundfile as sf,pyloudnorm as pyln,imageio_ffmpeg
R=24000
meter=pyln.Meter(R)
def bpf(x,f,kind='highpass'):
    return sosfilt(butter(2,f,fs=R,btype=kind,output='sos'),x)
def read(n):
    x,s=sf.read('takes/'+n+'.wav');assert s==R
    x=bpf(x,78)
    # Keep consonants and breaths, trim only dead air.
    e=np.sqrt(np.maximum(0,uniform_filter1d(x*x,240)))
    q=np.flatnonzero(e>np.percentile(e,96)*.024)
    x=x[max(0,q[0]-1050):q[-1]+1680]
    x=x*10**((-17.6-meter.integrated_loudness(x))/20)
    lv=np.sqrt(np.maximum(0,uniform_filter1d(x*x,3600)))
    gv=np.clip((.091/(lv+.003))**.28,.69,1.24)
    x*=uniform_filter1d(gv,2700)
    # Tame sibilant consonants gently.
    hi=bpf(x,6300); s=np.sqrt(np.maximum(0,uniform_filter1d(hi**2,900)))
    x-=hi*np.clip((s-.019)*5.4,0,.33)
    x=x*10**((-17.1-meter.integrated_loudness(x))/20)
    # Compress only pauses longer than 0.4 s within a take.
    y=x[:len(x)//240*240].reshape(-1,240)
    quiet=(np.sqrt(np.mean(y*y,axis=1))<.0055)
    edges=np.diff(np.r_[False,quiet,False].astype(int))
    mask=np.ones(len(x),bool)
    for a,b in zip(np.where(edges==1)[0],np.where(edges==-1)[0]):
        if b-a>41:mask[(a+17)*240:(b-17)*240]=False
    x=x[mask]
    # Slightly relax the three fastest phrases; keep natural pitch.
    rates={'out':.92,'all':.93,'model':.95,'why':1.035,'rules':1.03,'hook':1.04,'shift':1.02}
    speed=rates.get(n,1)
    if speed!=1:
        cmd=[imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-f','f32le','-ar',str(R),'-ac','1','-i','pipe:0','-af','atempo='+str(speed),'-f','f32le','pipe:1']
        x=np.frombuffer(sp.run(cmd,input=x.astype('f4').tobytes(),capture_output=True,check=True).stdout,dtype='f4').astype(float)
    x[:220]*=np.linspace(0,1,220);x[-550:]*=np.linspace(1,0,550)
    return x
def split(x,phrases):
    y=np.abs(x);m=uniform_filter1d(y,2400)
    weights=[len(re.sub(r'[，。！、？]','',s))+.8*s.count('，') for s in phrases]
    edges=[0.]
    for p in np.cumsum(weights)[:-1]/sum(weights):
        mid=int(len(x)*p);s=max(1,mid-int(.78*R));end=min(len(x)-1,mid+int(.78*R))
        k=np.argmin(m[s:end]+.007*((np.arange(s,end)-mid)/(.78*R))**2)+s
        edges.append(k/R)
    edges.append(len(x)/R)
    return edges
def stamp(t):
    ms=round(1000*t)
    return f'{ms//3600000:02d}:{(ms//60000)%60:02d}:{(ms//1000)%60:02d},{ms%1000:03d}'
spec=json.loads(Path('pieces.json').read_text(encoding='utf8'))
wait=[.52,.18,.35,.43,.28,.48,.55,.33,.22,.52,.63,.49,.18,.4,.45,.55,.54,.36,1.83]
alt={'这根线，正好从这个孔中间穿过去。':'这根线正好从这个孔中间穿过去','我又把那五十二份有问题的文件，全跑了一遍。':'我又把那 52 份有问题的文件全跑了一遍','两边都修好了四十八份。':'两边都修好了 48 份','十二次整板测试，它只做对了八次。':'12 次整板测试，它只做对了 8 次','就这么一个弯，少绕了差不多零点八五毫米。':'就这么一个弯，少绕了差不多 0.85 毫米'}
L=[];start=.19;out=[];allsub=[]
for i,(n,*ss) in enumerate(spec):
    x=read(n);cut=split(x,ss)
    subs=[]
    for j,s in enumerate(ss):
        sub=dict(s=alt.get(s,s).rstrip('。 ，'),t=round(start+cut[j]-.055,3),end=round(start+cut[j+1]+(.10 if j==len(ss)-1 else -.058),3))
        subs.append(sub);allsub.append(sub)
    t=start+len(x)/R+wait[i]
    L.append(dict(name=n,start=round(start-.10,4),end=round(t-.10,4),subs=subs,voice=round(start,4)))
    out.append((start,x));print(n,round(start,2),round(len(x)/R,2),[round(k,2) for k in cut])
    start=t
L[0]['start']=0;L[-1]['end']=math.ceil(start*30)/30
for a,b in zip(allsub,allsub[1:]):a['end']=min(a['end'],round(b['t']-.006,3))
Path('edit.json').write_text(json.dumps(L,indent=1,ensure_ascii=False),encoding='utf8')
Path('PCB-Route-Lab-v2.zh-CN.srt').write_text('\n\n'.join(f"{k+1}\n{stamp(v['t'])} --> {stamp(v['end'])}\n{v['s']}" for k,v in enumerate(allsub))+'\n',encoding='utf8')
count=round(L[-1]['end']*R);vox=np.zeros(count);fx=np.zeros((count,2));bed=np.zeros_like(fx)
for t,x in out:vox[round(t*R):round(t*R)+len(x)]+=x
rng=np.random.default_rng(3512)
def add(target,t,y,pan=0):
    i=round(t*R);l=min(len(y),count-i)
    if i<0 or l<=0:return
    target[i:i+l,0]+=y[:l]*(1-pan);target[i:i+l,1]+=y[:l]*(1+pan)
def click(t,gain=1):
    for d,k in [(0,1),(.071,.48)]:
        u=np.arange(round(.082*R))/R
        y=bpf(rng.standard_normal(len(u)),4300,'lowpass')*.34
        y+=.46*np.sin(2*np.pi*1197*u)+.62*np.sin(2*np.pi*448*u)
        add(fx,t+d,y*np.exp(-u*173)*k*.055*gain,.12)
for i,p in [(1,.54),(3,.38),(4,.42),(5,.045),(7,.26),(8,.03),(12,.09),(15,.04),(17,.13)]:
    r=L[i];click(r['start']+(r['end']-r['start'])*p)
for i in [12,14]:
    r=L[i];t=r['start'];dur=r['end']-t
    for step in np.arange(.12,.64,.068):
        u=np.arange(round(.07*R))/R
        hit=(rng.normal(size=len(u))*.16+np.sin(2*math.pi*rng.uniform(290,545)*u)*.29)*np.exp(-104*u)
        add(fx,t+dur*step,hit*.036,rng.uniform(-.25,.25))
# Quiet original muted electric-piano punctuation with purposeful gaps for the close-ups.
def pluck(t,midi,vel,side):
    f=440*2**((midi-69)/12);u=np.arange(round(R*2.55))/R
    env=(1-np.exp(-u*205))*np.exp(-u*2.1)
    z=2*math.pi*f*u
    y=(np.sin(z+.23*np.sin(2*z)*np.exp(-u*6))+.23*np.sin(2.002*z)+.08*np.sin(3.001*z))*env
    add(bed,t,y*vel,side);add(bed,t+.171,y*vel*.11,-side)
for ix in [0,8,11,15,18]:
    t=L[ix]['start']+.035
    chords=[[48,55,62,64],[41,53,57,64],[43,55,59,62],[45,52,55,60],[41,53,57,64]]
    for k in range(2 if ix!=18 else 3):
        chord=chords[(ix+k)%len(chords)]
        for j,n in enumerate(chord):pluck(t+1.41*k+j*.047,n,.012 if j else .017,(j-1.5)*.13)
        pluck(t+1.41*k+.79,chord[-1]+7,.007,.13)
# Room floor sits below the conversational voice, with only a very short early reflection.
room=bpf(rng.standard_normal(count),2400,'lowpass');room=bpf(room,110)*.00082
master=bed+fx+(vox+room)[:,None]
for dt,amp,pan in [(.014,.032,-.24),(.031,.018,.18),(.045,.012,.22)]:
    add(master,dt,bpf(vox,3600,'lowpass')*amp,pan)
master[:1200]*=np.linspace(0,1,1200)[:,None];master[-22000:]*=np.linspace(1,0,22000)[:,None]
master*=10**((-15.8-meter.integrated_loudness(master))/20)
peak=maximum_filter1d(np.max(np.abs(master),axis=1),size=1488)
g=np.minimum(1,.826/(peak+1e-8));master*=uniform_filter1d(g,size=650)[:,None]
sf.write('mix.wav',master,R,subtype='PCM_24');sf.write('voice.wav',vox,R,subtype='PCM_24')
print('length',count/R,'LUFS',meter.integrated_loudness(master),'peak',np.max(np.abs(master)),flush=True)

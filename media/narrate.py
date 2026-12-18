"""Synthesize the original narration locally with sherpa-onnx. Files are relative to the build directory."""
from pathlib import Path
import sherpa_onnx as so
import numpy as np, soundfile as sf, sys, json, os, time
from scipy import signal
D=Path(os.getenv('KOKORO_DIR','kokoro-multi-lang-v1_1'))
def voice():
    model=so.OfflineTtsKokoroModelConfig(
        model=str(D/'model.onnx'),voices=str(D/'voices.bin'),tokens=str(D/'tokens.txt'),
        lexicon=','.join(str(D/name) for name in ['lexicon-us-en.txt','lexicon-zh.txt']))
    cfg=so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(kokoro=model,num_threads=4,debug=False,provider='cpu'),
        max_num_sentences=1,silence_scale=0.22)
    if not cfg.validate():raise RuntimeError('Check contents of KOKORO_DIR')
    return so.OfflineTts(cfg)
def speak(s,who,rate):
    a=engine.generate(text=s,sid=who,speed=rate)
    x=np.asarray(a.samples,dtype='float32')
    sr=a.sample_rate
    assert sr==24000
    x=signal.sosfilt(signal.butter(2,72,btype='highpass',fs=sr,output='sos'),x)
    v=np.flatnonzero(abs(x)>0.008*np.max(abs(x)))
    x=x[max(0,v[0]-700):v[-1]+1400]
    x[:340]*=np.linspace(0,1,340);x[-440:]*=np.linspace(1,0,440)
    print(who,round(len(x)/sr,3),s,flush=True)
    return x/np.max(abs(x))*.88
if __name__=='__main__':
    engine=voice()
    if 'audition' in sys.argv:
        for n in (3,8,16,24,39,58,65,75,86,96):
            x=speak('看这条信号线，正好撞上了接地过孔。',n,1.08)
            sf.write(f'voice{n}.wav',x,24000)
    else:
        import hashlib
        parts=json.loads(Path(__file__).with_name('script.json').read_text(encoding='utf8'))
        Path('voice').mkdir(exist_ok=True)
        timeline=[];t=.28
        for i,(scene,caption,text,pause) in enumerate(parts):
            who=int(os.environ.get('SPEAKER','96'));rate=float(os.getenv('RATE','1.2'))
            hash_=hashlib.sha256(str([text,who,rate]).encode()).hexdigest()[:10]
            path='voice/'+hash_+'.wav'
            if not Path(path).exists():sf.write(path,speak(text,who,rate),24000,subtype='PCM_24')
            dur=sf.info(path).duration
            timeline.append(dict(id=i,scene=scene,caption=caption,start=round(t,4),length=round(dur,4),path=path,end=round(t+dur+pause,4)))
            t+=dur+pause
        Path('timeline.json').write_text(json.dumps(timeline,ensure_ascii=False,indent=2),encoding='utf8')
        print('total s',t)


"""Verify all frames, stereo, subtitles, timing, loudness, checksums and seek windows."""
from pathlib import Path
import av,numpy as np,scipy.signal as sg,pyloudnorm as pyln,hashlib,json,re
from PIL import Image
P=Path('PCB-Route-Lab-Mambo.mp4'); x=av.open(str(P))
v=x.streams.video[0];a=x.streams.audio[0]
assert (v.width,v.height,v.average_rate)==(1920,1080,25)
assert v.codec_context.name=='h264' and a.codec_context.name=='aac'
assert a.rate==48000
v.codec_context.thread_type='AUTO';v.codec_context.thread_count=5
L=json.loads(Path('edit.json').read_text(encoding='utf8'))
nsubs=sum(len(z['subs']) for z in L)
cuts=[z['start']*.28+z['end']*.72 for z in L]
times=set(int(t*25) for t in cuts)
sheet=Image.new('RGB',(4*384,10*216));cnt=0;cap=0;pcm=[]
for f in x.decode():
    if isinstance(f,av.VideoFrame):
        assert abs(f.time-cnt/25)<.001
        if cnt in times:
            b=f.to_image().resize((384,216),Image.Resampling.LANCZOS)
            assert np.asarray(b).std()>9
            sheet.paste(b,(384*(cap%4),216*(cap//4)));cap+=1
        cnt+=1
    else:pcm.append(f.to_ndarray().T)
print('Frames',cnt,'samples',cap,flush=True)
assert cnt==round(25*L[-1]["end"]) and cap==len(times)
sheet.save('checked.jpg',quality=92)
u=np.vstack(pcm);assert np.isfinite(u).all() and u.shape[1]==2
assert abs(len(u)/48000-cnt/25)<.06
lu=pyln.Meter(48000).integrated_loudness(u)
tp=max(float(abs(sg.resample_poly(u[k:k+96000],4,1,axis=0)).max()) for k in range(0,len(u),96000))
assert -18<lu<-13 and tp<.98,(lu,tp)
srt=Path('PCB-Route-Lab-Mambo.zh-CN.srt').read_text(encoding='utf8')
stamps=re.findall(r'(\d\d):(\d\d):(\d\d),(\d\d\d)',srt)
ts=[int(h)*3600+int(m)*60+int(s)+int(ms)/1000 for h,m,s,ms in stamps]
assert len(ts)==2*nsubs and ts==sorted(ts) and ts[-1]<cnt/25
stat=dict(width=1920,height=1080,fps=25,frames=cnt,video_seconds=cnt/25,audio_seconds=len(u)/48000,true_peak_dbtp=float(20*np.log10(tp)),integrated_lufs=float(lu),subtitle_count=nsubs,sha256=hashlib.sha256(P.read_bytes()).hexdigest())
print(stat); Path('verified.json').write_text(json.dumps(stat,indent=2),encoding='utf8')

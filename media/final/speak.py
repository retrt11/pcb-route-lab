from pathlib import Path
import time,sys,os,traceback,json,datetime,random
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false',OMP_NUM_THREADS='4')
def log(*args): print(time.strftime("%H:%M:%S"),*args,flush=True)
log('torch importing')
import torch, soundfile as sf, numpy as np
torch.set_num_threads(4); torch.set_grad_enabled(False)
log('torch',torch.__version__,torch.cuda.get_device_name())
from qwen_tts import Qwen3TTSModel
log('load')
model=Qwen3TTSModel.from_pretrained('voice',device_map='cuda:0',dtype=torch.bfloat16,attn_implementation="sdpa")
log('ready',model.get_supported_speakers())
D=Path('takes');D.mkdir(exist_ok=True)
def main(j):
    jobs=json.loads(j.read_text(encoding='utf-8-sig'))
    for batch in jobs:
        recs=[r for r in batch['items'] if not (D/(r[0]+'.wav')).exists()]
        if not recs:continue
        texts=[x[1] for x in recs]
        voices=[x[2] for x in recs]
        inst=[x[3] for x in recs]
        seed=batch.get('seed',7712)
        torch.manual_seed(seed);random.seed(seed);np.random.seed(seed)
        log('start',[(x[0],x[2]) for x in recs])
        t=time.perf_counter()
        with torch.inference_mode():
            wavs,sr=model.generate_custom_voice(text=texts,language=['Chinese']*len(recs),speaker=voices,instruct=inst,
                do_sample=True,temperature=batch.get('temp',.82),subtalker_temperature=.85,top_k=45,repetition_penalty=1.045,max_new_tokens=batch.get('cap',200))
        log('done',round(time.perf_counter()-t,2),'sr',sr,'GB',round(torch.cuda.max_memory_allocated()/1e9,2))
        for w,r in zip(wavs,recs,strict=True):
            assert np.isfinite(w).all()
            path=D/(r[0]+'.wav')
            sf.write(path,w,sr,subtype='PCM_24')
            log(r[0],round(len(w)/sr,2),r[1])
main(Path('voice-prompts.json'))

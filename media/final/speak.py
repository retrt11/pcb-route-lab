from init import *
import math,json,traceback,random
from scipy.signal import resample_poly
torch.set_grad_enabled(False)
device='cuda' if torch.cuda.is_available() else 'cpu'
dtype=torch.float16 if device=='cuda' else torch.float32
def model(m):
    return m.eval().to(device=device,dtype=dtype)
def log(*a):print(time.strftime('%X'),*a,flush=True)
class HParams:
    def __init__(self,**kwargs): self.__dict__.update(kwargs)
    def keys(self):return self.__dict__.keys()
    def __getitem__(self,key):return self.__dict__[key]
def unpack(m):
    if isinstance(m,HParams):m=vars(m)
    if isinstance(m,dict):return {k:unpack(v) for k,v in m.items()}
    return m
def load_voice():
    global decoder,vq,ver,rate,prompt,refs,tokenizer,roberta
    root=B/'models'
    with torch.serialization.safe_globals([(HParams,'utils.HParams')]):
        s=torch.load(root/'manbo_e8_s168.pth',map_location='cpu',weights_only=True)
    h=unpack(s['config'])
    d=h['data'];rate=d['sampling_rate']
    ver='v1' if s['weight']['enc_p.text_embedding.weight'].shape[0]==322 else 'v2'
    h['model'].update(semantic_frame_rate='25hz',version=ver)
    log('SoVITS',rate,ver)
    vq=SynthesizerTrn(d['filter_length']//2+1,h['train']['segment_size']//d['hop_length'],n_speakers=d['n_speakers'],**h['model'])
    if hasattr(vq,'enc_q'):del vq.enc_q
    miss=vq.load_state_dict(s['weight'],strict=False)
    log('SoVITS params',str(miss)[:130]);assert not miss.missing_keys
    vq=model(vq);del s
    g=torch.load(root/'manbo-e10.ckpt',map_location='cpu',weights_only=True)
    decoder=Text2SemanticDecoder(g['config'],top_k=3)
    decoder.load_state_dict({k.removeprefix('model.'):v for k,v in g['weight'].items()});decoder=model(decoder);del g
    log('decoder ready')
    hf=G/'pretrained_models'
    hub=model(HubertModel.from_pretrained(str(hf/'chinese-hubert-base'),local_files_only=True))
    x,sr=sf.read(root/'refer.wav',dtype='float32')
    if x.ndim>1:x=x.mean(axis=1)
    def wav(r):
        y=resample_poly(x,r//math.gcd(sr,r),sr//math.gcd(sr,r))
        return torch.tensor(y,device=device)
    a=wav(rate).unsqueeze(0)
    refs=[spectrogram_torch(a,d['filter_length'],rate,d['hop_length'],d['win_length'],center=False).to(dtype=dtype)]
    x16=torch.cat([wav(16000),torch.zeros(int(.30*rate),device=device)]).to(dtype=dtype)
    feats=hub(x16[None])['last_hidden_state'].transpose(1,2)
    prompt=vq.extract_latent(feats)[0,0].unsqueeze(0)
    del hub
    log('prompt',prompt.shape)
    rp=str(hf/'chinese-roberta-wwm-ext-large')
    tokenizer=AutoTokenizer.from_pretrained(rp,local_files_only=True)
    roberta=model(AutoModelForMaskedLM.from_pretrained(rp,local_files_only=True))
    log('all ready')
def prepare(text):
    ph,lengths,norm=clean_text(text,'zh',ver)
    ids=cleaned_text_to_sequence(ph,ver)
    inp=tokenizer(norm,return_tensors='pt').to(device)
    y=roberta(**inp,output_hidden_states=True).hidden_states[-3][0,1:-1]
    assert y.shape[0]==len(lengths),(text,norm,len(lengths),y.shape)
    ix=np.repeat(np.arange(len(lengths)),lengths)
    return ids,y[torch.tensor(ix,dtype=torch.long,device=device)].T
def utter(n,text,seed,speed=1.02,top=6,temp=0.94):
    torch.manual_seed(seed);random.seed(seed);np.random.seed(seed)
    st=time.time()
    phone,bert=prepare(text)
    ids=torch.tensor([phone0+phone],device=device,dtype=torch.long)
    bf=torch.cat([bert0,bert],dim=1)[None]
    toks,num=decoder.infer_panel(ids,torch.tensor([ids.shape[1]],device=device),prompt,bf,top_k=top,top_p=.95,temperature=temp,early_stop_num=min(695,int(len(text)*17+85)),repetition_penalty=1.35)
    codes=toks[:,-num:].unsqueeze(0)
    y=vq.decode(codes,torch.tensor([phone],device=device),refs,speed=speed)[0,0].float().cpu().numpy()
    assert np.isfinite(y).all() and np.max(np.abs(y))>.03
    y=y/max(1,np.max(np.abs(y))*1.02)
    fp=B/'takes'/(n+'.wav')
    sf.write(str(fp),resample_poly(y,24000//math.gcd(rate,24000),rate//math.gcd(rate,24000)),24000,subtype='PCM_24')
    log('TAKE',n,round(len(y)/rate,2),round(time.time()-st,2),text)
if __name__=='__main__':
    (B/'takes').mkdir(exist_ok=True)
    load_voice()
    phone0,bert0=prepare('大家好，欢迎来到我的频道，今天给大家分享一个有趣的内容。')
    jobs=json.loads((B/'voice-jobs.json').read_text(encoding='utf8'))
    for entry in jobs:utter(*entry)
    log('finished')

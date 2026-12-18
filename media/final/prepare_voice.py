"""Download the upstream code and weights. Do not redistribute the model or prompt recording."""
import hashlib, requests, zipfile,shutil, json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
engine=Path('engine')
model_root=engine/'GPT_SoVITS'/'pretrained_models'
base='https://huggingface.co/lj1995/GPT-SoVITS/resolve/main/'
def fetch(url,dest,sha=None):
    dest=Path(dest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists() and (not sha or hashlib.sha256(dest.read_bytes()).hexdigest()==sha):return dest
    tmp=dest.with_suffix(dest.suffix+'.part')
    with requests.get(url,timeout=(15,150),stream=True) as res, tmp.open('wb') as target:
        res.raise_for_status()
        h=hashlib.sha256()
        for block in res.iter_content(1024*512):
            h.update(block)
            target.write(block)
    if sha and h.hexdigest()!=sha:raise ValueError('Unexpected digest for '+str(dest))
    if dest.suffix=='.json':json.loads(tmp.read_text(encoding='utf8'))
    tmp.replace(dest)
    return dest
def extract(asset,folder,only_models=False):
    with zipfile.ZipFile(asset) as z:
        for entry in z.namelist():
            if entry.endswith('/') or '/' not in entry:continue
            if only_models:
                if '/models/' not in entry or Path(entry).name not in ('manbo-e10.ckpt','manbo_e8_s168.pth','refer.wav'):continue
                dest=folder/Path(entry).name
            else:dest=folder/entry.split('/',1)[1]
            if not dest.resolve().is_relative_to(folder.resolve()):raise RuntimeError('invalid archive path')
            dest.parent.mkdir(exist_ok=True,parents=True)
            with z.open(entry) as src,dest.open('wb') as out:shutil.copyfileobj(src,out)
def voice():
    url='https://github.com/Tsukimisaka/MamboTTS/releases/download/v1.2.1/MamboTTS-v1.2.1-full.zip'
    extract(fetch(url,'tts.zip','8c4e67356a34a347628deeb99680db16ab5daf8f3321cf6e4cd97ebbcdd8bbe3'),Path('models'),True)
def code():
    url='https://codeload.github.com/RVC-Boss/GPT-SoVITS/zip/04a44eb977586645f33594b72af13a035a2056c6'
    extract(fetch(url,'gsv.zip','21c421dc7734e276433787008f097b871041b1e11b2855b64df23492aeaf6467'),engine)
    p=engine/'GPT_SoVITS'/'text'/'chinese2.py'
    raw=p.read_text(encoding='utf8')
    assert 'is_g2pw = True  #' in raw
    p.write_text(raw.replace('is_g2pw = True  #','is_g2pw = False  #'),encoding='utf8')
if __name__=='__main__':
    with ThreadPoolExecutor(5) as pool:
        jobs=[pool.submit(code),pool.submit(voice)]
        for name,meta,h in [('chinese-hubert-base','preprocessor_config.json','24164f129c66499d1346e2aa55f183250c223161ec2770c0da3d3b08cf432d3c'),('chinese-roberta-wwm-ext-large','tokenizer.json','e53a693acc59ace251d143d068096ae0d7b79e4b1b503fa84c9dcf576448c1d8')]:
            for file in (meta,'config.json','pytorch_model.bin'):
                jobs.append(pool.submit(fetch,base+name+'/'+file,model_root/name/file,h if file.endswith('.bin') else None))
        for job in jobs:job.result()
    print('Ready to render the Mandarin narration.')

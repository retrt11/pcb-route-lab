from pathlib import Path
import subprocess as sp,time,os,sys,signal,json
model=Path("dense/Qwen3.8-27B-UD-Q4_K_M.gguf")
t0=time.time()
while not model.exists():
    if time.time()-t0>600:raise SystemExit("Download time limit")
    time.sleep(2)
p=Path("dense.stop")
if p.exists():p.unlink()
args=['llama13/llama-server.exe','-m',str(model),'--host','127.0.0.1','--port','19838','-ngl',sys.argv[1] if len(sys.argv)>1 else '99','-c','2048','-np','4','-b','1024','-ub','512','--no-webui','--no-warmup','--threads','8','-fa','on']
with open('dense13_server.log','wb') as log:
    proc=sp.Popen(args,stdout=log,stderr=sp.STDOUT,creationflags=sp.CREATE_NO_WINDOW)
    Path("dense.pid").write_text(str(proc.pid))
    try:
        while proc.poll() is None and not p.exists() and time.time()-t0<1840:time.sleep(.5)
    finally:
        if proc.poll() is None:proc.terminate();proc.wait(20)
    print(proc.returncode)

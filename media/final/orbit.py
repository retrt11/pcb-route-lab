"""KiCad 10 ray-traced camera move. Every frame is a separate 3-D CAD render."""
import subprocess as sp,os,sys,math,time,datetime
from pathlib import Path
root=Path(os.getenv('PCB_LAB','../../pcb-route-lab'))
cli=Path(os.getenv('KICAD_CLI','../../kicad/bin/kicad-cli.exe'))
base=root/'data/repair/own_test_003/base.kicad_pcb'
D=Path("orbit");D.mkdir(exist_ok=True)
env=dict(os.environ,KICAD_CONFIG_HOME=str(Path("renderconfig").resolve()))
t=time.monotonic()
for i in range(85):
    dst=D/f'k{i:03}.png'
    if dst.exists():continue
    u=i/84
    v=.5-.5*math.cos(math.pi*u)
    args=['pcb','render','--width','1792','--height','1008','--quality','basic','--background','transparent','--perspective','--rotate',f'{-53+39*v:.3f},{-8+12*u:.3f},{24-31*u:.3f}','--zoom',f'{1.15+.17*v:.3f}','--light-top','0.74','--light-camera','0.24','--light-side','0.42','--output',str(dst),str(base)]
    a=sp.run([str(cli),*args],capture_output=True,timeout=25,env=env,creationflags=sp.CREATE_NO_WINDOW)
    if a.returncode: print(a.stderr.decode('utf8','replace')[-500:]);break
    print(time.strftime('%H:%M:%S'),dst,round(time.monotonic()-t,2),flush=True)

"""Offline front end for the file repair workflow. No HTTP service is started."""
from __future__ import annotations
import os,sys,json,subprocess,traceback,queue,threading,time
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
HERE=Path(__file__).resolve().parents[1]
from paths import KICAD_CLI
EXE=KICAD_CLI.with_name("pcbnew.exe" if os.name=="nt" else "pcbnew")
INK="#132e37"; TEAL="#006957"; MUTED="#536d74"; BG="#f0f5f4"
def detail(r):
    start=r["before"];end=r.get("after")
    state={"clean":"未检出错误，保留输入板","corrected":"修复副本已通过复检","manual":"仍需人工确认，未导出修复板","planned":"已定位到可处理的走线"}[r["status"]]
    items=[state,"",f"输入文件  {r['name']}",f"原板错误  {start['errors']}    警告  {start['warnings']}    未连接  {start['unconnected']}"]
    if end:items.append(f"修复错误  {end['errors']}    警告  {end['warnings']}    未连接  {end['unconnected']}")
    if r.get('input_unchanged'):items.append("原板和原项目文件的 SHA-256 均未改变。")
    for e in r.get("edits",[]):
        if e['kind']=='detour':note=("模型排序后局部绕障" if e.get("model") else "按几何规则绕障") if 'order' in e else '局部绕障建议'
        elif e['kind']=='bridge':note="补齐同层同宽的共线断点"
        else:note=f"线宽从 {e['old_width']:.4g} mm 调为 {e['width']:.4g} mm"
        items.append(f"{e['net']}   {e['layer']}   {note}")
    if r.get('chosen'):
        for e in r["chosen"]:
            if e['kind']=="detour":items.append(f"{e['net']}   采用候选 {e['candidate']}，增加 {e['extra_mm']:.3f} mm。")
    items+=r.get('notes',[])
    if r.get('status')=="manual" and r.get("attempts"):items.append(f"{len(r['attempts'])} 次候选检查未通过，详见 report.json。")
    if r.get('corrected'):items+=["","修复副本",r["corrected"]]
    items+=["","通过 DRC 仅表示满足本次检查的规则。生产前需复核原理图、信号完整性和生产工艺。"]
    return "\n".join(items)
def run_one(path,out,protect,inspect,reserve,backend,progress):
    from repair import examine,prepare_scores,apply
    progress("正在读取板文件和同名项目规则，执行 KiCad 检查…")
    r=examine(path,out,protect=protect)
    if not inspect:
        if any(o["kind"]=="detour" for o in r['edits']):
            progress("正在用本地 Qwen 为候选路径排序。首次加载约需数十秒。" if backend=="model" else "按几何规则筛选局部绕障路径…")
        prepare_scores([r],views=1,reserve=reserve,backend=backend)
        progress("正在生成局部修改并独立复检…")
        r=apply(r)
    note=detail(r)
    (out/"检查说明.txt").write_text(note,encoding="utf-8-sig")
    return r,note
class App:
    def __init__(self,win,path=None):
        self.win=win;win.title("PCB 纠错助手  ·  本地版");win.configure(bg=BG)
        win.geometry("840x685");win.minsize(760,650)
        self.path=tk.StringVar(value=str(path) if path else "")
        self.protection=tk.StringVar()
        self.low=tk.BooleanVar(value=True)
        self.model=tk.BooleanVar(value=False)
        self.events=queue.Queue();self.busy=False;self.out=None;self.fixed=None
        self.win.protocol("WM_DELETE_WINDOW",self.close)
        head=tk.Frame(win,bg=INK,padx=26,pady=16);head.pack(fill="x")
        tk.Label(head,text="PCB 纠错助手",font=("Microsoft YaHei UI",19,"bold"),anchor="w",fg="white",bg=INK).pack(side="left")
        tk.Label(head,text="Qwen4-35B-A3B   /   Strata    ·    KiCad 10",font=("Segoe UI",11),fg="#c1e4dd",bg=INK).pack(side="right")
        body=tk.Frame(win,bg=BG,padx=25,pady=15);body.pack(fill="both",expand=True)
        def label(parent,s,size=10,fg=MUTED,bold=False):
            return tk.Label(parent,text=s,bg=BG,fg=fg,anchor="w",font=("Microsoft YaHei UI",size,"bold" if bold else "normal"))
        def button(p,s,callback,main=False):
            return tk.Button(p,text=s,command=callback,font=("Microsoft YaHei UI",10,"bold"),bg=TEAL if main else "#dae8e6",
             fg="white" if main else INK,disabledforeground="#8ca09c",relief="flat",bd=0,padx=13,pady=7,cursor="hand2")
        label(body,"选择 KiCad 板文件",12,INK,True).pack(fill='x')
        line=tk.Frame(body,bg=BG);line.pack(fill="x",pady=(6,3))
        self.entry=tk.Entry(line,textvariable=self.path,font=("Segoe UI",11),relief="solid",borderwidth=1)
        self.entry.pack(side="left",fill="x",expand=True,ipady=5,padx=(0,8))
        self.pick=button(line,"选择文件",self.browse);self.pick.pack(side="left")
        self.demo=button(line,"载入示例",self.load_example);self.demo.pack(side="left",padx=(8,0))
        label(body,"可将同名 .kicad_pro 和 .kicad_dru 放在板文件旁。所有检查均在副本上完成。",9).pack(fill="x",pady=4)
        opts=tk.Frame(body,bg=BG);opts.pack(fill="x",pady=(6,9))
        label(opts,"禁止改动的网络").pack(side="left")
        self.nets=tk.Entry(opts,textvariable=self.protection,font=("Segoe UI",10))
        self.nets.pack(side="left",fill="x",expand=True,ipady=3,padx=10)
        label(opts,"按原名填写，用逗号分隔",9).pack(side="left")
        tk.Checkbutton(opts,text="启用 Qwen 模型",bg=BG,activebackground=BG,variable=self.model,font=("Microsoft YaHei UI",10),fg=INK).pack(side="right",padx=6)
        tk.Checkbutton(opts,text="多留显存",bg=BG,activebackground=BG,variable=self.low,font=("Microsoft YaHei UI",10),fg=INK).pack(side="right",padx=(12,0))
        act=tk.Frame(body,bg=BG);act.pack(fill="x",pady=(0,6))
        self.startbtn=button(act,"纠错并复检",lambda:self.launch(False),True);self.startbtn.pack(side="left")
        self.auditbtn=button(act,"仅检查",lambda:self.launch(True));self.auditbtn.pack(side="left",padx=8)
        self.folder=button(act,"查看结果目录",lambda:self.open_dir());self.folder.pack(side="right")
        self.openbtn=button(act,"打开修复板",self.open_fix);self.openbtn.pack(side="right",padx=8)
        self.folder.configure(state="disabled");self.openbtn.configure(state="disabled")
        self.pb=ttk.Progressbar(body,mode="indeterminate");self.pb.pack(fill="x",pady=(5,4))
        self.state=label(body,"等待输入",10,TEAL,True);self.state.pack(fill="x",pady=(2,8))
        self.log=tk.Text(body,bg="white",fg=INK,wrap="word",font=("Microsoft YaHei UI",10),relief="flat",padx=14,pady=10,spacing3=3)
        self.log.pack(fill="both",expand=True)
        self.put("可处理的局部问题\n\n•  直线段与过孔、部分焊盘或机械孔间距不足\n•  同层、同网、同宽的共线断线\n•  项目规则明确指出的线宽不足\n\n锁定、成组和指定保护的走线不会被主动改写。未完成复检时，程序只给出诊断。\n\n可以先载入示例，查看自建板上的两处短路如何处理。")
        label(body,"默认纯规则，可选本地模型    ·    原板保留    ·    结果写入 results / repairs",9).pack(fill="x",pady=(7,0))
        win.after(150,self.poll)
    def close(self):
        if self.busy:messagebox.showinfo("正在运行","请等本次复检结束后关闭，原板始终保留。");return
        self.win.destroy()
    def put(self,s):
        self.log.configure(state="normal");self.log.delete("1.0","end");self.log.insert("end",s);self.log.configure(state="disabled")
    def browse(self):
        p=filedialog.askopenfilename(title="选择 PCB",filetypes=[("KiCad PCB","*.kicad_pcb")])
        if p:self.path.set(p);self.openbtn.configure(state="disabled")
    def open_dir(self):
        if os.name=="nt":os.startfile(str(self.out))
        else:subprocess.Popen(["open" if sys.platform=="darwin" else "xdg-open",str(self.out)])
    def load_example(self):
        self.path.set(str(HERE/"data"/"repair"/"own_test_003"/"base.kicad_pcb"));self.openbtn.configure(state="disabled")
    def open_fix(self):
        if self.fixed and self.fixed.is_file():
            subprocess.Popen([str(EXE),str(self.fixed)],cwd=EXE.parent)
    def launch(self,inspect):
        if self.busy:return
        p=Path(self.path.get().strip().strip('"'))
        if p.suffix.lower()!=".kicad_pcb" or not p.is_file():messagebox.showinfo("选择文件","请选择已经保存的 .kicad_pcb 原件。");return
        nets=[s.strip() for s in self.protection.get().replace("，",",").split(",") if s.strip()]
        backend="model" if self.model.get() else "rules"
        reserve=7600 if self.low.get() else 1800
        self.out=HERE/"results"/"repairs"/datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.busy=True;self.fixed=None
        for w in (self.pick,self.demo,self.startbtn,self.auditbtn,self.openbtn,self.folder,self.entry,self.nets):w.configure(state="disabled")
        self.state.configure(text="正在初始化…");self.pb.start(20);self.put("正在读取文件。首次运行时会加载推理和几何检查模块。")
        def task():
            try:
                result=run_one(p,self.out,nets,inspect,reserve,backend,lambda msg:self.events.put(("progress",msg)))
                self.events.put(("done",result))
            except Exception:
                self.events.put(("error",traceback.format_exc()))
        threading.Thread(target=task,daemon=False).start()
    def poll(self):
        try:
            while True:
                type_,payload=self.events.get_nowait()
                if type_=="progress":self.state.configure(text=payload);continue
                self.busy=False;self.pb.stop()
                for w in (self.pick,self.demo,self.startbtn,self.auditbtn,self.entry,self.nets):w.configure(state="normal")
                if self.out and self.out.is_dir():self.folder.configure(state="normal")
                if type_=="done":
                    r,text=payload;self.put(text);self.state.configure(text=text.splitlines()[0])
                    if r.get('corrected'):self.fixed=Path(r["corrected"]);self.openbtn.configure(state="normal")
                else:self.state.configure(text="未能完成，原件保留");self.put(payload)
        except queue.Empty:pass
        self.win.after(140,self.poll)
def main():
    if "--self-test" in sys.argv:
        win=tk.Tk();win.withdraw();ui=App(win);ui.load_example();win.update_idletasks()
        assert Path(ui.path.get()).is_file() and EXE.is_file()
        win.destroy();print("Tk OK")
        return
    win=tk.Tk();app=App(win,sys.argv[1] if len(sys.argv)>1 else None);win.mainloop()
if __name__=="__main__":main()

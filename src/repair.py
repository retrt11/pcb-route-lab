"""Safe, file-only KiCad local repair. Keep diagnostics and release only independently rechecked copies."""
import argparse,datetime,tempfile,sys,time,os,concurrent.futures as cf
from repair_plan import *
from kicad import WORK,ROOT,check_drc
LETTERS = "ABCD"
def write_json(p,obj):
    Path(p).parent.mkdir(parents=True,exist_ok=True)
    Path(p).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
def stamp():return datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
def examine(p,out,*,protect=(),max_offset=3.2,max_gap=12.,reuse=False):
    p=Path(p).resolve();out=Path(out).resolve()
    if p.suffix.lower()!=".kicad_pcb" or not p.is_file():raise ValueError("需要现有的 .kicad_pcb 文件")
    if out==p.parent or out in p.parents:raise ValueError("请选择一个新的输出子目录")
    if out.exists() and (out/'report.json').is_file() and not reuse:raise FileExistsError(out)
    h=hashes(p)
    inp=clone(p,out/"input"/p.name)
    if reuse and p.with_suffix('.drc.json').exists():
        shutil.copyfile(p.with_suffix('.drc.json'),inp.with_suffix('.drc.json'))
        drc=getdrc(inp);ev=items(drc)
        summary=dict(errors=sum(x['severity']=='error' for x in ev),warnings=sum(x['severity']=='warning' for x in ev),unconnected=len(drc['unconnected_items']),version=drc['kicad_version'])
    else:summary=check_drc(inp);drc=getdrc(inp)
    rec=dict(source=str(p),name=p.name,source_sha256=h,output_dir=str(out),before=summary,
        protected=list(protect),metadata="Only unlocked, ungrouped tracks are editable. All board, project and rule input files are preserved.",
        status='inspecting',notes=[],edits=[])
    if not summary["errors"] and not summary["unconnected"]:
        rec['status']='clean'
    else:
        b=PCB(inp)
        ops,notes=plan_from_board(b,drc,protect,max_offset,max_gap)
        rec.update(status="planned" if ops else "manual",edits=ops,notes=notes)
    write_json(out/"plan.json",rec)
    return rec
def prepare_scores(records,views=1,reserve=None,backend="model"):
    grids=[];entries=[]
    for r in records:
        for item in r.get('edits',[]):
            if item['kind']=="detour":
                grids.append([c['raster'] for c in item["candidates"]]);entries.append(item)
    print("detour requests",len(entries),"distinct",len(set(map(tuple,grids))),flush=True)
    for rec in records:
        rec["backend"] = backend if any(e["kind"]=="detour" for e in rec["edits"]) else "none"
    if not entries:
        return records
    if backend == "rules":
        for item in entries:
            paths = item["candidates"]
            legal = [i for i, c in enumerate(paths) if c["points"] and "X" not in c["raster"]]
            legal.sort(key=lambda i:(paths[i]["extra_mm"], i))
            item.update(model=None, order=legal, strategy="shortest-legal")
        return records
    if backend != "model":
        raise ValueError("Choose model or rules")
    from local_predict import infer, PACK
    lg,_=infer(grids,views=views,reserve=reserve)
    for item,row in zip(entries,lg):
        order=[int(v) for v in np.argsort(-row)]
        legal=[v for v in order if 'X' not in item["candidates"][v]["raster"]]
        item.update(model=PACK.name,views=views,logits=[round(float(v),6) for v in row],raw_top=LETTERS[order[0]],
            top_geometric_ok=order[0] in legal,order=legal)
    return records
def patch(b,edits,ranks):
    repl={};new=[];chosen=[]
    for op,k in zip(edits,ranks):
        tr=b.tracks[op['track']];a=op["kind"]
        if a=="bridge":
            new.append(tr.replace(op['points'],new=True,seed="bridge"));chosen.append({"kind":a,"net":tr.net,"points":op["points"]})
        else:
            if tr.span in repl:raise ValueError("同一走线需要多类改动，需人工复核")
            if a=='width':
                repl[tr.span]=tr.replace(op["points"],width=op['width']);chosen.append({k:op[k] for k in ("kind","net","old_width","width","points")})
            else:
                idx=op["order"][k];c=op['candidates'][idx]
                if 'X' in c["raster"] or not c["points"]:raise ValueError("Blocked lane")
                pts=c["points"]
                assert np.allclose(pts[0],tr.start,rtol=0,atol=.000001) and np.allclose(pts[-1],tr.end,rtol=0,atol=.000001)
                repl[tr.span]=tr.replace(pts)
                chosen.append(dict(kind=a,net=tr.net,layer=tr.layer,candidate=LETTERS[idx],rank=k,points=pts,extra_mm=c["extra_mm"]))
    return b.edit(repl,new),chosen
def guarded_result(path,old,summary):
    d=getdrc(path)
    added=counts(d)-counts(old)
    ok=not added and not summary["errors"] and not summary["unconnected"] and not d.get("unconnected_items")
    return bool(ok),[list(k) for k in added]
def apply(rec,attempts=6):
    out=Path(rec['output_dir']);source=Path(rec['source']);inp=out/"input"/source.name
    old=getdrc(inp);ops=rec.get("edits",[])
    rec['attempts']=[]
    if rec['status']=="planned":
        board=PCB(inp)
        rec['status']="manual"
        counts_=[len(op['order']) if op['kind']=="detour" else 1 for op in ops]
        if len(counts_)>64:
            rec["notes"].append("本次局部改线超过 64 处，保留问题清单")
            counts_=[]
        for index,rank in enumerate(product(*map(range,counts_))):
            if index>=attempts or not counts_:break
            try:txt,choices=patch(board,ops,rank)
            except ValueError as e:rec['notes'].append(str(e));break
            with tempfile.TemporaryDirectory(prefix="pcb_repair_") as td:
                trial=clone(inp,Path(td)/source.name)
                trial.write_bytes(txt.encode('utf8'))
                drc=check_drc(trial)
                ok,added=guarded_result(trial,old,drc)
                rec['attempts'].append(dict(ranks=list(rank),scores=drc,new_issues=added[:12],accepted=False))
                if not ok:continue
                # Refill into a temporary copy and run a second verification before publication.
                check_drc(trial,save=True)
                again=check_drc(trial)
                ok,added=guarded_result(trial,old,again)
                if not ok:
                    rec['attempts'][-1].update(second_pass=again,new_issues=added[:12])
                    continue
                if hashes(source)!=rec['source_sha256']:raise RuntimeError("输入在处理期间发生变化，取消导出")
                # Use the encoded edit only if the source has no zones. If zones are present,
                # deliver KiCad's freshly refilled serialization and preserve original rules.
                if re.search(r'\(\s*zone\s',txt):
                    outbytes=trial.read_bytes()
                else:outbytes=txt.encode('utf8')
                final=out/"corrected"/source.name
                final.parent.mkdir(exist_ok=True)
                for ext in (".kicad_pro",".kicad_dru"):
                    if inp.with_suffix(ext).is_file():shutil.copyfile(inp.with_suffix(ext),final.with_suffix(ext))
                # Confirm exact publishable byte stream with the original sidecars, including project-specific rules.
                with tempfile.TemporaryDirectory(prefix="pcb_verify_") as vdir:
                    v=clone(inp,Path(vdir)/source.name)
                    v.write_bytes(outbytes);summary=check_drc(v)
                    ok,added=guarded_result(v,old,summary)
                    if not ok:rec['attempts'][-1].update(final_pass=summary,new_issues=added[:12]);continue
                    final.write_bytes(outbytes)
                    shutil.copyfile(v.with_suffix(".drc.json"),final.with_suffix(".drc.json"))
                rec.update(status="corrected",after=summary,chosen=choices,corrected=str(final),output_hash=sha(final))
                rec['attempts'][-1]["accepted"]=True
                break
    rec["input_unchanged"]=rec['source_sha256']==hashes(source)
    assert rec["input_unchanged"]
    write_json(out/"report.json",rec)
    return rec
def public(rec):
    return dict(name=rec["name"],backend=rec.get("backend"),status=rec["status"],before=rec["before"],after=rec.get('after'),
                source_preserved=rec["input_unchanged"],output=rec.get("corrected"),report=str(Path(rec['output_dir'])/"report.json"))
def main():
    p=argparse.ArgumentParser(description="输入 KiCad 板。局部修复后独立 DRC 复检，绝不覆盖原件。")
    p.add_argument("boards",nargs="+",type=Path)
    p.add_argument("--out",default=WORK/"results"/"repairs",type=Path)
    p.add_argument("--protect-net",action="append",default=[])
    p.add_argument("--max-offset",type=float,default=3.2)
    p.add_argument("--max-gap",type=float,default=12.)
    p.add_argument("--views",type=int,choices=[1,4],default=1)
    p.add_argument("--reserve",type=int,default=None,help="MiB")
    p.add_argument("--backend", choices=["rules","model"],default="rules", help="绕障路径排序，默认纯几何规则")
    p.add_argument("--inspect",action="store_true")
    a=p.parse_args()
    if not 0<a.max_offset<=10 or not 0<a.max_gap<=100:raise ValueError("偏移或补线范围过大")
    out=a.out/stamp()
    recs=[examine(p,out/f"{j+1:02}_{p.stem}",protect=a.protect_net,max_offset=a.max_offset,max_gap=a.max_gap) for j,p in enumerate(a.boards)]
    if a.inspect:
        print("仅检查，未改板",out)
        for r in recs:print(r["name"],r["before"],len(r["edits"]),"项建议")
        return
    prepare_scores(recs,a.views,a.reserve,a.backend)
    for r in recs:
        r=apply(r);print(json.dumps(public(r),ensure_ascii=False,indent=2))
        print({"manual":"需要人工复核，未生成修复板","corrected":"修复成功，原件未改动","clean":"无 DRC 错误，未改动"}[r["status"]])
if __name__=="__main__":main()

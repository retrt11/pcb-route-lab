"""One descriptive, paired figure. Run in this directory after grade.py --kicad."""
import os,sys,json,csv
from pathlib import Path
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
mpl.rcParams.update({'pdf.fonttype':42,'ps.fonttype':42,'svg.fonttype':'none','font.size':8,
     'axes.unicode_minus':False,'font.family':'sans-serif','savefig.facecolor':'white','figure.facecolor':'white'})
def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def font(b=False):
    src=[os.getenv('CHINESE_BOLD' if b else 'CHINESE_FONT'), '../Studio/CN840.ttf' if b else '../Studio/CN555.ttf',
    'C:/Windows/Fonts/msyhbd.ttc' if b else 'C:/Windows/Fonts/msyh.ttc',
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc' if b else '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc']
    p=next((p for p in src if p and Path(p).exists()),None)
    if not p:raise SystemExit('Please set CHINESE_FONT and CHINESE_BOLD to CJK font files.')
    return FontProperties(fname=p)
reg=font(); bld=font(True)
d=read('metrics_verified.json')
ds,fs=[d[k]['challenge_ngram'] for k in ('dense27','flash_next')]
g=d['paired']['challenge_ngram']
assert g['n']==144 and ds['complete'] and fs['complete']
aa,bb=[read('checks/'+k+'_challenge_ngram.json')['decisions'] for k in ('dense27','flash_next')]
keys=[k for k in read('cases.json') if k['part']=='challenge' and k['mode']=='ngram']
assert len(set(k['hash'] for k in keys))==136
with open('paired.csv','w',encoding='utf-8-sig',newline='') as w:
    wr=csv.writer(w)
    wr.writerow(['index','board','group','net','prompt_sha256','expected','27B','Flash-Next','27B_correct','Flash_correct','27B_physical','Flash_physical'])
    for a,b,k in zip(aa,bb,keys,strict=True):
        assert a['idx']==b['idx']==k['index'] and a['target']==b['target']==k['gold']
        wr.writerow([a['idx'],a['board'],a['group'],k['net'],k['hash'],a['target'],a['pred'],b['pred'],int(a['correct']),int(b['correct']),int(a['ok']),int(b['ok'])])
den=['all','default','override','switch','hold','missing']
lab=['全部指令','沿用项目默认','覆盖项目默认','切换布线目标','暂停或不支持','缺少项目资料']
colors=['#0B5C8D','#B9441E']
ink='#112C40';muted='#456073';grid='#D9E3E8'
fig=plt.figure(figsize=(7.20472441,4.56692913),dpi=300)
ax=fig.add_axes([.229,.262,.399,.515])
ax.set(xlim=(0,100),ylim=(-.53,5.53))
ax.set_axis_off()
def ft(x,y,s,sz=8,c=ink,bold=False,ha='left'):
    return fig.text(x,y,s,fontproperties=bld if bold else reg,fontsize=sz,color=c,ha=ha,va='center')
def row(y):return .262+.515*(y+.53)/6.06
def rule(y,c=grid,w=.62):
    fig.add_artist(Line2D([.036,.964],[y,y],transform=fig.transFigure,color=c,lw=w,zorder=-1))
def marker(x,y,kind):
    fig.add_artist(Line2D([x],[y],transform=fig.transFigure,marker=['o','D'][kind],markersize=[5.5,5.2][kind],
         markeredgewidth=.6,markerfacecolor=colors[kind],markeredgecolor='white',ls='none'))
ft(.036,.938,'同样的项目经验，两款模型怎样执行布线要求？',14,ink,True)
ft(.036,.868,'Qwen3.8  ·  4 块底板上的 144 条中文指令  ·  相同输入，直接选一个动作，未加外部规则',8.1,muted)
header=.804
ft(.036,header,'指令类型',7.7,muted,True)
ft(.429,header,'动作正确率',7.7,muted,True,'center')
marker(.678,header,0);ft(.691,header,'27B',7.75,colors[0],True)
marker(.768,header,1);ft(.780,header,'Flash-Next',7.55,colors[1],True)
ft(.957,header,'差值',7.75,muted,True,'right')
rule(.778)
fig.add_artist(Rectangle((.036,row(5)-.039),.928,.078,facecolor='#EFF4F7',edgecolor='none',transform=fig.transFigure,zorder=-3))
for x in (0,25,50,75,100):
    ax.plot([x,x],[-.39,5.36],lw=.55,color=grid,clip_on=False,zorder=0)
    ft(.229+.399*x/100,.239,str(x)+'%',7.3,muted,False,'center')
for i,k in enumerate(den):
    y=5-i;n=sum(k=='all' or q['group']==k for q in aa)
    a,b=[v['answers'] if i==0 else v['groups'][k] for v in (ds,fs)]
    x1,x2=[100*j/n for j in (a,b)]
    assert n==[144,32,32,32,32,16][i]
    ft(.046,row(y),lab[i],8.65 if i==0 else 8.3,ink,i==0)
    ax.plot([x1,x2],[y,y],lw=1.8,solid_capstyle='round',color='#90A7B4',zorder=1)
    for j,x in enumerate((x1,x2)):
        # For a tie, the circle surrounds the smaller diamond at the same coordinate.
        ax.plot(x,y,marker=['o','D'][j],ms=([9.2,4.6] if a==b else [6.6,6.1])[j],
             markeredgewidth=.72,markerfacecolor=colors[j],markeredgecolor='white',
             color=colors[j],clip_on=False,zorder=2+j,ls='none')
    for x,value,c in zip([.709,.817],[a,b],colors):
        ft(x,row(y),f'{value}/{n}',8.3,c,i==0,'center')
    diff=(b-a)*100/n
    s=(f'{diff:+.1f}' if diff else '0.0').replace('-','−')
    ft(.957,row(y),s,8.65,colors[int(diff>0)] if diff else muted,i==0,'right')
    if i==0:rule(row(y)-.041)
rule(.207)
ft(.036,.166,f"同题逐条比对　　双方答对 {g['both']}　　仅 Flash-Next 答对 {g['flash_only']}　　仅 27B 答对 {g['dense_only']}　　双方答错 {g['neither']}",8.15,ink,True)
ft(.036,.107,'差值为 Flash-Next 减去 27B 的百分点。相同输入合并推理，共 136 个唯一提示。动作答对不保证整板合格。',7.12,muted)
ft(.036,.060,'本机量化版本为 27B UD-Q4_K_M 和 Flash-Next GSQ-RCO IQ2_XS。推理引擎不同，结果仅描述本次部署。',7.12,muted)
fig.canvas.draw()
s=Path(os.getenv('NATURE_FIGURE_SCRIPTS',Path.home()/'.codex/skills/nature-figure/scripts'))
if (s/'audit_panel_alignment.py').is_file():
    sys.path.insert(0,str(s))
    from audit_panel_alignment import require_matplotlib_panel_alignment
    require_matplotlib_panel_alignment(fig,json_out='chart.alignment.json',overlay_svg='chart.alignment.svg',tolerance_pt=1.5,gutter_tolerance_pt=1.5,strict=True)
fig.savefig('comparison.tiff',dpi=600,pil_kwargs={'compression':'tiff_lzw'})
for p,dpi in [('preview.png',155),('comparison.png',400),('comparison.pdf',400),('comparison.svg',400)]:
    fig.savefig(p,dpi=dpi)
plt.close(fig)

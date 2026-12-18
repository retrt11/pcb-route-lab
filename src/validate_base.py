from qwen_tail import *
from bench import labels
from metrics import metrics
torch.set_num_threads(5)
with torch.no_grad():
    model=Tail()
    h=torch.from_numpy(np.load(WORK/"data"/"validation.npz")["states"])
    y=labels("valid")
    a=model.normalize(h)
    x=model.mix(a)
    l=F.linear(x,model.head).numpy()
    print(metrics(l,y))
    print("predictions",np.bincount(l.argmax(-1)))
    print("Confusion by true row:")
    print(np.bincount(4*y+l.argmax(-1),minlength=16).reshape(4,4))
    for name,m in [("R39",a),("mixer",x),("logits",torch.tensor(l))]:
        print(name,"RMS",m.square().mean().sqrt().item(),"feature variation",m.std(0).square().mean().sqrt().item())
    print("sample spread",np.percentile(l,[0,25,50,75,100]))
    print("correct logit mean",l[np.arange(len(y)),y].mean(),"all mean",l.mean())

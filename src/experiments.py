from train import *
def experiments(parts,device,tag="series",trials=("head","norm","mixer","down"),threads=5):
    torch.set_num_threads(threads)
    data=load_data(parts)
    if device=="cuda":
        print('device',torch.cuda.get_device_name(),flush=True)
    options=dict(head=(.00012,.00065,0.),norm=(.00042,.00068,0.),mixer=(.00009,.00055,0.),down=(.00014,.00055,0.),
        regularized=(.000065,.0005,.09),up=(.00022,.0007,.01))
    runs={}
    for variant in trials:
        name=f"{tag}_{parts}_{variant}"
        lr,hlr,drop=options[variant]
        mode="mixer" if variant=="regularized" else variant
        s=fit(name,data,device,mode,lr,hlr,batch=128,epochs=100,patience=12,seed=SEED,dropout=drop)
        runs[name]=dict(epoch=s['best_epoch'],val=s['best'],s8=s['quantized'],stop=s['stop'])
        (WORK/"results"/f"{tag}_{parts}.json").write_text(json.dumps(runs,indent=2),encoding='utf8')
    print('Best by val CE',min(runs,key=lambda n:runs[n]['val']['nll']),flush=True)
if __name__=="__main__":
    experiments(int(sys.argv[1]),sys.argv[2],sys.argv[3],sys.argv[4:])

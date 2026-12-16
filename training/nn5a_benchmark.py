"""NN.5A D/E/F controlled CPU capacity benchmark; no market training.
Six synthetic experts x 128 aligned candidates, one strategy per origin.
All distributions are artificial oracle labels, not executed returns.
"""
import argparse, gc, json, math, platform, statistics, time
import torch
from torch import nn
from torch.nn import functional as F
WIDTHS={'D':1344,'E':1936,'F':2752}
E,C,K=6,128,4
COST=.15

def data(n,seed,shift=False):
    g=torch.Generator().manual_seed(seed)
    rand=lambda *s:torch.randn(*s,generator=g)
    regime=torch.randint(0,4,(n,),generator=g)
    if shift: regime=torch.where(torch.rand(n,generator=g)<.55,3,regime)
    r=F.one_hot(regime,4).float()
    latent=rand(n,C,3);latent[:,:,0]+=.35*rand(n,1)
    def decode(z):return torch.cat(((z[...,:1]*.85-.15).sigmoid(),F.softplus(z[...,1:]*.45+.35)),dim=-1)
    y=decode(latent)
    table=torch.tensor([[.30,.40,.55,.75,.9,1.0],[.9,.65,.30,.40,.65,.85],[.85,.75,.6,.45,.30,.40],[.38,.50,.75,.90,.48,.65]])
    z=decode(latent[:,None]+rand(n,1,C,3)*.25+rand(n,E,C,3)*table[regime][:,:,None,None])
    valid=(torch.rand(n,E,C,1,generator=g)>.05).float()
    return torch.cat((z*valid,valid),-1),r,y

class Residual(nn.Module):
    def __init__(self,w):
        super().__init__();self.norm=nn.LayerNorm(w);self.a=nn.Linear(w,w);self.b=nn.Linear(w,w)
    def forward(self,x):return x+.35*self.b(F.gelu(self.a(self.norm(x))))

class Orchestrator(nn.Module):
    def __init__(self,w):
        super().__init__();self.proj=nn.Linear(C*K,128);self.timeframe=nn.Parameter(torch.randn(E,128)*.02)
        self.attn=nn.TransformerEncoderLayer(128,4,256,dropout=0,batch_first=True,norm_first=True)
        self.entry=nn.Linear(E*128+4,w);self.blocks=nn.Sequential(*(Residual(w) for _ in range(4)))
        self.context=nn.Sequential(nn.LayerNorm(w),nn.Linear(w,128),nn.GELU())
        self.local=nn.Sequential(nn.Linear(E*K+128+4,128),nn.GELU(),nn.Linear(128,64),nn.GELU(),nn.Linear(64,3))
    def forward(self,x,r):
        t=self.attn(self.proj(x.flatten(2))+self.timeframe)
        h=self.context(self.blocks(self.entry(torch.cat((t.flatten(1),r),-1))))
        z=self.local(torch.cat((x.transpose(1,2).flatten(2),h[:,None].expand(-1,C,-1),r[:,None].expand(-1,C,-1)),-1))
        return torch.cat((z[:,:,:1].sigmoid(),F.softplus(z[:,:,1:])),dim=-1)

def utility(y):return y[:,:,0]*y[:,:,1]-(1-y[:,:,0])*y[:,:,2]-COST

def objective(p,y):return F.mse_loss(p,y)+.5*F.mse_loss(utility(p),utility(y))

@torch.inference_mode()
def metrics(p,y):
    u=utility(p);a=utility(y);best=u.argmax(1);pred=u.gather(1,best[:,None]).squeeze(1);selected=a.gather(1,best[:,None]).squeeze(1);ok=pred>0
    return {'loss':float(objective(p,y)),'utility_rmse':float(F.mse_loss(u,a).sqrt()),'top1_oracle_match':float((best==a.argmax(1)).float().mean()),'coverage':float(ok.float().mean()),'accepted_oracle_positive_fraction':float((selected[ok]>0).float().mean()) if ok.any() else None,'mean_accepted_oracle_net':float(selected[ok].mean()) if ok.any() else None,'mean_oracle_regret':float((a.max(1).values.clamp_min(0)-torch.where(ok,selected,0)).mean())}

@torch.inference_mode()
def predict(model,x,r):return torch.cat([model(x[i:i+32],r[i:i+32]) for i in range(0,len(x),32)])

def baseline(x):return x[:,:,:,:3].sum(1)/x[:,:,:,3:].sum(1).clamp_min(1)

def run(steps=32,seeds=(41,73),threads=4,test_seed=310):
    torch.set_num_threads(threads);torch.set_num_interop_threads(1)
    x,r,y=data(1024,110);vx,vr,vy=data(256,210);tx,tr,ty=data(512,test_seed,True)
    report={'scope':'synthetic oracle proposal benchmark, not trading qualification','torch':torch.__version__,'platform':platform.platform(),'threads':threads,'steps':steps,'batch':32,'train_origins':1024,'validation_origins':256,'test_origins':512,'seeds':list(seeds),'test_seed':test_seed,'synthetic_stressed_cost':COST,'baseline_test':metrics(baseline(tx),ty),'variants':{}}
    for key,w in WIDTHS.items():
        runs=[]
        for seed in seeds:
            torch.manual_seed(seed);model=Orchestrator(w);n=sum(p.numel() for p in model.parameters());opt=torch.optim.AdamW(model.parameters(),lr=3e-4,weight_decay=.01,foreach=False);g=torch.Generator().manual_seed(seed+500);perm=torch.randperm(len(x),generator=g)
            start=time.perf_counter();model.train()
            for i in range(steps):
                if i and i%32==0:perm=torch.randperm(len(x),generator=g)
                idx=perm[(i%32)*32:(i%32+1)*32];opt.zero_grad(set_to_none=True);loss=objective(model(x[idx],r[idx]),y[idx]);loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.0);opt.step()
            elapsed=time.perf_counter()-start;model.eval();val=metrics(predict(model,vx,vr),vy);test=metrics(predict(model,tx,tr),ty)
            with torch.inference_mode():
                for _ in range(12):model(tx[:1],tr[:1])
                timings=[]
                for j in range(40):
                    t=time.perf_counter_ns();model(tx[j:j+1],tr[j:j+1]);timings.append((time.perf_counter_ns()-t)/1e6)
            runs.append({'seed':seed,'params':n,'fp16_weight_mib':2*n/2**20,'fp32_weight_mib':4*n/2**20,'train_seconds':elapsed,'val':val,'test':test,'latency_median_ms':statistics.median(timings),'latency_p95_ms':sorted(timings)[math.ceil(.95*len(timings))-1]})
            del opt,model,loss;gc.collect()
            print(key,json.dumps(runs[-1]),flush=True)
        report['variants'][key]=runs
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--steps',type=int,default=32);p.add_argument('--seeds',type=int,nargs='+',default=[41,73]);p.add_argument('--threads',type=int,default=4);p.add_argument('--test-seed',type=int,default=310);p.add_argument('--out',default='nn5a_results.json');a=p.parse_args();result=run(a.steps,tuple(a.seeds),a.threads,a.test_seed);open(a.out,'w').write(json.dumps(result,indent=2)+'\n')

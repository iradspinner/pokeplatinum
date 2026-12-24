"""The shared network at work in one fight, alone or under a small network of the fight's own that learns only the difference."""
import pickle; from un import *; import xs
from xs import np, math
class UNet:
    def __init__(s,W,D,E,F,n,f): s.ws=W if isinstance(W,list) else [W]; s.D,s.E,s.F=[np.asarray(a,np.float32) for a in(D,E,F)]; s.n,s.f=n,f
    def logit(s,X):
        t=tens(X.astype(np.float32),s.D,s.E,s.F,s.n,s.f); return sum(s.run(w,*t) for w in s.ws)/len(s.ws)
    def run(s,w,P,al,G,lp,lb):
        R=lambda a:np.maximum(a,0)
        z=R(R(P@w["a.weight"].T+w["a.bias"])@w["b.weight"].T+w["b.bias"])*al[...,None]
        F=R(np.concatenate([z.max(1),z.sum(1)/6],-1)@w["c.weight"].T+w["c.bias"])*lb[...,None]; M=R(np.concatenate([z.max(2),z.sum(2)/6],-1)@w["d.weight"].T+w["d.bias"])*lp[...,None]
        x=np.concatenate([F.sum(1)/3,M.sum(1)/3,F.max(1),G],-1); return (R(R(x@w["e.weight"].T+w["e.bias"])@w["f.weight"].T+w["f.bias"])@w["o.weight"].T+w["o.bias"])[:,0]
    def many(s,X): return np.concatenate([1/(1+np.exp(-s.logit(X[i:i+4000]))) for i in range(0,len(X),4000)])
    def one(s,x): return float(1/(1+np.exp(-s.logit(x[None])[0])))
class RNet(xs.Net):
    """sigmoid(shared logit + own logit), the own part starting at nothing."""
    def __init__(s,u,d,h=64,h2=24,seed=0): super().__init__(d,h=h,h2=h2,seed=seed); s.u=u; s.W[4][:]=0
    def raw(s,X): a,b,c,d,e,f=s.W; return np.maximum(np.maximum(X@a+b,0)@c+d,0)@e+f
    def one(s,x): z=float(s.u.logit(x[None])[0]+s.raw(x[None])[0]); return 1/(1+math.exp(-max(-30,min(30,z))))
    def many(s,X): return np.concatenate([1/(1+np.exp(-(s.u.logit(X[i:i+4000])+s.raw(X[i:i+4000])))) for i in range(0,len(X),4000)])
    def fit(s,X,Y,Wt,epochs=4,bs=256,lr=2e-3,wd=1e-4,rng=None):
        n=len(X); rng=rng or np.random.default_rng(0); L=0; U=np.concatenate([s.u.logit(X[i:i+4000]) for i in range(0,n,4000)])
        for ep in range(epochs):
            p=rng.permutation(n); L=0
            for i in range(0,n,bs):
                j=p[i:i+bs]; x=X[j]; y=Y[j]; w=Wt[j]; a,b,c,d,e,f=s.W; h=np.maximum(x@a+b,0); g=np.maximum(h@c+d,0); q=1/(1+np.exp(-(U[j]+g@e+f))); r=(q-y)*w/len(j); L+=float(np.sum(w*(q-y)**2))
                ge=g.T@r; gf=np.array([r.sum()],np.float32); dg=np.outer(r,e)*(g>0); gc=h.T@dg; gd=dg.sum(0); dh=(dg@c.T)*(h>0); ga=x.T@dh; gb=dh.sum(0); s.t+=1
                for k,G in enumerate((ga,gb,gc,gd,ge,gf)):
                    s.m[k]=0.9*s.m[k]+0.1*G; s.v[k]=0.999*s.v[k]+0.001*G*G; s.W[k]=(s.W[k]-lr*(s.m[k]/(1-0.9**s.t)/(np.sqrt(s.v[k]/(1-0.999**s.t))+1e-7)+wd*s.W[k])).astype(np.float32)
        return L/n

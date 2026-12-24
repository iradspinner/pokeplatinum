"""Options ranked by how they did elsewhere: a running advantage per (my Pokemon, enemy, option), and only the best-ranked few opened at first (progressive unpruning)."""
import xs
from xs import *
class SearchP(xs.Search):
    m0=2; mk=1.2; pw=1.0
    def __init__(s,*a,**k): super().__init__(*a,**k); s.H=H0 if H0 is not None else {}
    def akey(s,nd,a):
        b=nd.b; return (b.p.active if not nd.rep else -1,b.b.active,a[1].name if a[0]=="move" else a[1])
    def open(s,nd):
        super().open(nd); k=len(nd.acts); H=s.H; nd.draws=None
        if k<=2: nd.ai=nd.ai; nd.draws=(list(range(k)),[0.0]*k,None); return
        p=[]; ks=[]
        for a in nd.acts:
            key=s.akey(nd,a); ks.append(key); h=H.get(key); p.append(h[0]*h[1]/(h[1]+4.0) if h else 0.0)
        nd.draws=(sorted(range(k),key=lambda i:-p[i]-0.004*s.rng.random()),p,ks)
    def pick(s,nd):
        k=len(nd.acts)
        if k==1: return 0
        od,p,_=nd.draws; m=min(k,s.m0+int(s.mk*math.sqrt(nd.N))); lg=math.log(nd.N+2); r=math.sqrt(lg); best=-9;bi=0; base=nd.V
        for i in od[:m]:
            n=nd.n[i]; v=nd.q[i]+s.c*math.sqrt(lg/n)+s.pw*p[i]/(n+1) if n else base+s.pw*p[i]+s.c*r
            if v>best: best=v;bi=i
        return bi
    def sim(s,root,limit=80,force=None):
        path=[]; nd=root; s.sims+=1; H=s.H
        while len(path)<limit:
            if nd.acts is None: s.open(nd)
            i=s.pick(nd) if (force is None or path) else force; outs=nd.out[i]
            if len(outs)<s.kw*(nd.n[i]+1)**s.alpha:
                ch,new=s.draw(nd,i); outs.append(ch); path.append((nd,i,ch))
                if new or not isinstance(ch,xs.Node): break
            else: ch=outs[s.rng.randrange(len(outs))]; path.append((nd,i,ch))
            if not isinstance(ch,xs.Node): break
            nd=ch
        s.dep+=len(path)
        for nd,i,ch in reversed(path):
            outs=nd.out[i]; q0=nd.V; nd.q[i]=s.gamma*sum(o.V if isinstance(o,xs.Node) else o for o in outs)/len(outs); nd.n[i]+=1; nd.N+=1; s.refresh(nd)
            ks=nd.draws[2]
            if ks:
                d=nd.q[i]-q0; h=H.get(ks[i])
                if h is None: H[ks[i]]=[d,1.0]
                else:
                    c=h[1]=min(h[1]+1,60.0); h[0]+=(d-h[0])/c
H0=None
xs.Search=SearchP

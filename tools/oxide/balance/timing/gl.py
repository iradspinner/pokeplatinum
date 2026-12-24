"""Nothing simulated is thrown away: one graph for the whole of learning. After each fit every stored position is valued again by the new network
and the values are passed back through every stored outcome until they settle (value iteration on the outcomes seen), at no simulation cost."""
from fast import *
class SearchG(xp.SearchP):
    def get(s,b,rep,par=None):
        k=hash(s.key(b,rep)); nd=s.nodes.get(k)
        if nd is not None: return nd,False
        nd=xs.Node(); nd.b=share(b,par); nd.rep=rep; nd.acts=None; nd.N=0; nd.ai=None; nd.x=np.array(s.feat(b,rep),np.float32); nd.V=nd.v0=(s.net.one(nd.x) if s.net is not None else s.leaf(nd.x,b)); s.nodes[k]=nd; return nd,True
import fz
class SearchL(fz.Light,SearchG): pass
def settle(S,net,sweeps=60,k0=1.0,lcb=0.04,chunk=20000):
    nds=list(S.nodes.values()); n=len(nds); ix={id(x):i for i,x in enumerate(nds)}
    if net is not None: v0=np.concatenate([net.many(np.stack([x.x for x in nds[i:i+chunk]])) for i in range(0,n,chunk)]).astype(np.float64)
    else: v0=np.array([x.v0 for x in nds])
    on=[];ch=[];eo=[];term=[];opt=[];cnt=[]
    for i,x in enumerate(nds):
        if x.acts is None: continue
        for a,o in enumerate(x.out):
            if not o: continue
            e=len(on); on.append(i); opt.append(a); cnt.append(len(o))
            for c in o:
                eo.append(e)
                if isinstance(c,xs.Node): ch.append(ix.get(id(c),-1)); 
                else: ch.append(n+len(term)); term.append(c)
                if ch[-1]==-1: ch[-1]=n+len(term); term.append(c.V)
    if not on: return nds,v0
    on=np.array(on);ch=np.array(ch);eo=np.array(eo);cnt=np.array(cnt,float);m=len(on); T=np.array(term,float); st=np.flatnonzero(np.r_[True,on[1:]!=on[:-1]]); un=on[st]; pen=lcb/np.sqrt(cnt); V=np.array([x.V for x in nds]) if net is None else v0.copy()
    seg=np.repeat(np.arange(len(st)),np.diff(np.r_[st,m]))
    for _ in range(sweeps):
        val=np.concatenate([V,T]); q=S.gamma*np.bincount(eo,val[ch],m)/cnt; l=q-pen; b=np.maximum.reduceat(l,st); hit=np.flatnonzero(l>=b[seg]); f=hit[np.r_[True,seg[hit][1:]!=seg[hit][:-1]]]
        w=cnt[f]/(cnt[f]+k0); nv=w*q[f]+(1-w)*v0[un]; d=np.abs(nv-V[un]).max(); V[un]=nv
        if d<0.002: break
    for i,x in enumerate(nds): x.v0=float(v0[i]); x.V=float(V[i])
    for e in range(m): nds[on[e]].q[opt[e]]=float(q[e])
    return nds,V
def feed(S,p,e):
    """A fight's own ending counts as one more outcome of every choice made on the way."""
    for nd,i,z in zip(p['visited'],p['ix'],e):
        if nd.acts is not None and nd.out[i] is not None: nd.out[i].append(float(z)/S.gamma)
def learn_graph(start,seed=0,per=120,K0=16,R=10,G=48,K=16,h=64,ep=6,sub=24000,temp=0.12,zmix=0.7,fresh=4,trial=16,lr=2e-3,lr2=5e-4,log=None,net=None,H=None,feat=None,c=0.06,wildp=0.0,vw=3.0,lo=4,keep=8000,every=0,judge=0,gw=0.5,minfit=0,ret=0,best=0):
    T0=time.process_time(); f=feat or xs.Feat(start); cfg=dict(c=c,pickby="q",fresh=fresh,cap=10**9); xp.H0=H if H is not None else {}; rng=random.Random(seed); r_=np.random.default_rng(seed); VX,VY=[],[]; tf=ts=0.0
    S=SearchL(start,net=net,feat=f,seed=seed+1,**cfg); xs.quiet=1
    def fit(net,ep,lr):
        nonlocal tf,ts
        t=time.process_time(); A=[x for x in S.nodes.values() if x.N>=lo]; 
        if len(A)>sub: A=[A[j] for j in r_.choice(len(A),sub,replace=False)]
        XX=np.stack([x.x for x in A]); YY=np.array([x.V for x in A],np.float32); WW=np.full(len(A),gw if VX else 1.0,np.float32)
        if VX: XX=np.concatenate([XX,np.array(VX,np.float32)]);YY=np.concatenate([YY,np.array(VY,np.float32)]);WW=np.concatenate([WW,np.full(len(VX),vw,np.float32)])
        net=net or Net(XX.shape[1],h=h,h2=24,seed=seed); L=net.fit(XX,np.clip(YY,0,1),WW,epochs=ep,lr=lr,rng=r_); tf+=time.process_time()-t
        t=time.process_time(); settle(S,net); ts+=time.process_time()-t; S.net=net; return net,math.sqrt(L),len(A)
    if per:
        for foes in range(1,len(start.b.mons)+1):
            vs=[]
            for j in range(per):
                b=scatter(start,rng,foes); b.dice=b.rng=None; nd,_=S.get(b,False)
                for _ in range(K0): S.sim(nd)
                vs.append(nd.V)
            S.freeze(); net,L,nA=fit(net,12 if foes<3 else 6,lr)
        if log: print(f"  endgames: {len(S.nodes)} positions, mean {np.mean(vs):.3f}, {time.process_time()-T0:.0f}s (fit {tf:.0f}, settle {ts:.0f})",file=log,flush=True)
    g=0; C=[]
    for r in range(R):
        w=d=m_=0; got=[]; said=[]; use=copy.deepcopy(net)
        for _ in range(G):
            wl=rng.randint(1,4) if rng.random()<wildp else 0
            p=play(S,start,10**6+seed*10**5+g,K,temp=temp,wild=wl); g+=1; e=ends(p,S.gamma)
            if ret: feed(S,p,e)
            for j,(nd,z) in enumerate(zip(p["visited"],e)): VX.append(nd.x);VY.append(nd.V if j<wl else zmix*z+(1-zmix)*nd.V)
            if not wl: w+=p["won"];d+=p["deaths"];m_+=1;got.append(e[0]);said.append(p["visited"][0].V)
        S.freeze(); C.append((float(np.mean(got)),r,use)); del VX[:-keep],VY[:-keep]
        net,L,nA=fit(net,ep,lr*(lr2/lr)**(r/max(1,R-1)))
        if log: print(f"  round {r}: {w}/{m_} won, {d/m_:.2f} faints, worth {np.mean(got):.3f} said {np.mean(said):.3f}, {len(S.nodes)} positions, err {L:.3f}, {time.process_time()-T0:.0f}s (fit {tf:.0f}, settle {ts:.0f}), turns {S.turns}",file=log,flush=True)
    if best:
        top=sorted([c for c in C if c[1]>=R//2 or R<4],key=lambda c:-c[0])[:2]; cand=[("last",net)]+[(f"round {c[1]}",c[2]) for c in top]
        if len(C)>=3:
            q=copy.deepcopy(net); L_=[net]+[c[2] for c in C[-2:]]; q.W=[sum(x.W[i] for x in L_)/len(L_) for i in range(len(q.W))]; cand.append(("average",q))
        def tr(nets,s0,n):
            out=[]
            for nm,x in nets:
                Z=xp.SearchP(start,net=x,feat=f,seed=1,c=0.06,pickby="q",fresh=0); z=[]
                for s in range(s0,s0+n): z.append(play(Z,start,s,K)["z"])
                out.append(float(np.mean(z)))
            return out
        H1=copy.deepcopy(xp.H0); a=tr(cand,900,best); o=sorted(range(len(cand)),key=lambda i:-a[i])[:2]; b=tr([cand[i] for i in o],900+best,best); i=max(range(2),key=lambda j:a[o[j]]+b[j]); net=cand[o[i]][1]
        if log: print("  playoff",[(c[0],round(v,3)) for c,v in zip(cand,a)],"then",[(cand[j][0],round(v,3)) for j,v in zip(o,b)],f"{time.process_time()-T0:.0f}s",file=log,flush=True)
        S.net=net; settle(S,net)
    return net,f,S,time.process_time()-T0
def read2(S,start,K,n,log,tag="",seed0=3000,ret=0):
    S.fresh=0; w=d=0;z=[]; t=time.process_time(); t0=S.turns
    for s in range(seed0,seed0+n):
        p=play(S,start,s,K)
        if ret: feed(S,p,ends(p,S.gamma))
        w+=p["won"]; d+=p["deaths"]; z.append(p["z"])
    e=time.process_time()-t; print(f"  READ {tag} K={K} won {w}/{n} faints {d/n:.2f} worth {np.mean(z):.3f} +- {np.std(z)/n**.5:.3f}, {e/n:.2f}s a fight, {(S.turns-t0)/n:.0f} turns",file=log,flush=True); return w,d/n,float(np.mean(z))
if __name__=="__main__":
    f,tag=sys.argv[1:3]; o=json.loads(sys.argv[3]) if len(sys.argv)>3 and sys.argv[3][0]=="{" else {}; n=o.pop("n",100); log=open(f"/tmp/ts/x-{f}-{tag}.txt","w"); Kj=o.pop("Kj",[16])
    for k in ("m0","mk","pw"):
        if k in o: setattr(xp.SearchP,k,o.pop(k))
    st,T,bk,start=fight(f)
    if o.pop("F2",0):
        import xf; xf.table(st,T,bk); xs.Feat=xf.Feat2
    net,ft,S,t=learn_graph(start,log=log,**o); pickle.dump((net,xp.H0),open(f"/tmp/ts/x-{f}-{tag}.pkl","wb")); print(f"LEARNED in {t:.0f}s, {S.turns} turns",file=log,flush=True)
    for k in Kj: read2(S,start,k,n,log,"same graph",ret=o.get('ret',0))
    reading(start,ft,net,16,n,log,"fresh graph")

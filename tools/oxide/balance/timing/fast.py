"""One six learned quickly: ranked options, few looks a decision. fast.py <fight> <tag> '{json}'"""
from xs import *
import xs,xp,copy
def learn_fast(start,seed=0,per=120,K0=16,R=12,G=48,K=16,h=64,ep=2,sub=16000,temp=0.12,zmix=0.7,avg=0.5,fresh=4,trial=16,keepbest=3,lr=2e-3,lr2=5e-4,log=None,net=None,H=None,feat=None,judge=0,Kj=16,c=0.06,wildp=0.0,every=0):
    T0=time.process_time(); f=feat or xs.Feat(start); cfg=dict(c=c,pickby="q",fresh=fresh); xp.H0=H if H is not None else {}; rng=random.Random(seed); X,Y,W=[],[],[]; VX,VY=[],[]; tf=0.0; r_=np.random.default_rng(seed); us=0
    def fit(net,ep,lr,n):
        nonlocal tf
        t=time.process_time(); XX=np.array(X,np.float32);YY=np.array(Y,np.float32);WW=np.array(W,np.float32)
        if len(XX)>n:
            j=np.sort(r_.choice(len(XX),n,replace=False)); XX=XX[j];YY=YY[j];WW=WW[j]
        if VX: XX=np.concatenate([XX,np.array(VX,np.float32)]);YY=np.concatenate([YY,np.array(VY,np.float32)]);WW=np.concatenate([0.5*WW,np.full(len(VX),3.0,np.float32)])
        net=net or Net(XX.shape[1],h=h,h2=24,seed=seed); L=net.fit(XX,YY,WW,epochs=ep,lr=lr,rng=r_); tf+=time.process_time()-t; return net,math.sqrt(L)
    if per:
        for foes in range(1,len(start.b.mons)+1):
            S=xp.SearchP(start,net=net,feat=f,seed=seed*77+foes,**cfg); vs=[]
            for j in range(per):
                b=scatter(start,rng,foes); b.dice=b.rng=None; nd,_=S.get(b,False)
                for _ in range(K0): S.sim(nd)
                vs.append(nd.V)
            a,b_,w=S.harvest(lo=4); X+=a;Y+=b_;W+=w; net,L=fit(net,10 if foes<3 else 5,lr,sub); us+=S.turns
        if log: print(f"  endgames: {len(X)} positions, mean {np.mean(vs):.3f}, {time.process_time()-T0:.0f}s of which fitting {tf:.0f}s",file=log,flush=True)
    slow=copy.deepcopy(net); g=0; C=[]
    for r in range(R):
        S=xp.SearchP(start,net=slow,feat=f,seed=seed*1000+r,**cfg); w=d=m_=0; got=[]; use=copy.deepcopy(slow)
        for _ in range(G):
            wl=rng.randint(1,4) if rng.random()<wildp else 0
            p=play(S,start,10**6+seed*10**5+g,K,temp=temp,wild=wl); g+=1; e=ends(p,S.gamma)
            for j,(nd,z) in enumerate(zip(p["visited"],e)): VX.append(nd.x);VY.append(nd.V if j<wl else zmix*z+(1-zmix)*nd.V)
            if not wl: w+=p["won"];d+=p["deaths"];m_+=1;got.append(e[0])
        C.append((float(np.mean(got)),r,use)); a,b_,ww=S.harvest(lo=4); X+=a;Y+=b_;W+=ww; del X[:-60000],Y[:-60000],W[:-60000]; del VX[:-8000],VY[:-8000]; us+=S.turns
        net,L=fit(net,ep,lr*(lr2/lr)**(r/max(1,R-1)),sub); slow.W=[avg*a+(1-avg)*b for a,b in zip(slow.W,net.W)]
        if log: print(f"  round {r}: {w}/{m_} won, {d/m_:.2f} faints, worth {np.mean(got):.3f}, {len(X)} positions, err {L:.3f}, {time.process_time()-T0:.0f}s of which fitting {tf:.0f}s, turns {us}",file=log,flush=True)
        if every and (r+1)%every==0 and judge: jt=time.process_time(); H1={k:list(v) for k,v in xp.H0.items()}; reading(start,f,slow,Kj,judge,log,tag=f"after round {r} at {jt-T0:.0f}s"); xp.H0=H1; T0+=time.process_time()-jt
    C=sorted(C,key=lambda c:-c[0])[:keepbest-1]+[(0,R,slow)]; best=None
    if trial:
        for g_,r,n_ in C:
            S=xp.SearchP(start,net=n_,feat=f,seed=7,**cfg); e=[]
            for i in range(trial): p=play(S,start,5*10**6+i,K); e.append(p["z"]-p["luck"])
            if best is None or np.mean(e)>best[0]: best=(float(np.mean(e)),n_,r)
        slow=best[1]
    return slow,f,xp.H0,time.process_time()-T0,us
def reading(start,f,net,K,n,log=sys.stdout,tag="",seed0=3000,fresh=0):
    S=xp.SearchP(start,net=net,feat=f,seed=1,c=0.06,pickby="q",fresh=fresh); w=d=0;z=[]; t=time.process_time()
    for s in range(seed0,seed0+n): p=play(S,start,s,K); w+=p["won"]; d+=p["deaths"]; z.append(p["z"])
    e=time.process_time()-t; print(f"  READ {tag} K={K} won {w}/{n} faints {d/n:.2f} worth {np.mean(z):.3f} +- {np.std(z)/n**.5:.3f}, {e/n:.2f}s a fight, {S.turns/n:.0f} turns",file=log,flush=True); return w,d/n,float(np.mean(z)),e/n
def fight(f):
    st,T,bk,fl,lead=pickle.load(open(f"/tmp/ts/f-{f}.pkl","rb")); pp.reset(); b=pp.make_battle(st,T,bk,fl,lead); b.dice=b.rng=None; return st,T,bk,b
if __name__=="__main__":
    f,tag=sys.argv[1:3]; o=json.loads(sys.argv[3]) if len(sys.argv)>3 else {}; n=o.pop("n",100); log=open(f"/tmp/ts/x-{f}-{tag}.txt","w")
    for k in ("m0","mk","pw"):
        if k in o: setattr(xp.SearchP,k,o.pop(k))
    st,T,bk,start=fight(f); net,ft,H,t,us=learn_fast(start,log=log,**o); pickle.dump((net,H),open(f"/tmp/ts/x-{f}-{tag}.pkl","wb")); print(f"LEARNED in {t:.0f}s, {us} turns",file=log)
    reading(start,ft,net,16,n,log); reading(start,ft,net,48,min(n,60),log)

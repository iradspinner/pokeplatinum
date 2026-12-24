"""Stored-outcome graph search with a value learned for the one fight in hand.
Each (position, option) keeps the turn outcomes already drawn, so a simulation re-simulates one new turn, not the whole line,
and ends at a learned value, not a play-out."""
from com import *
import math, numpy as np
STAGES=("atk","def","spa","spd","spe")
class Pending(Exception): pass
_HOOK={"on":False,"pre":None}
def quickrep(b):
    foe=b.b.cur(); best=None
    for i,m in enumerate(b.p.mons):
        if m.hp<=0 or i==b.p.active: continue
        d=fs.safe_attack(b,m,foe)[1]; t=fs.safe_attack(b,foe,m)[1]
        v=min(1.5,d/max(1,foe.hp))-min(1.5,t/max(1,m.hp))
        if best is None or v>best[0]: best=(v,i)
    return best[1] if best else None
_old=fs.player_replacement
def hook(b):
    if _HOOK["on"]:
        if b.p.cur().hp<=0 and not (b.b.alive() and b.b.cur().hp<=0):
            c=[i for i,m in enumerate(b.p.mons) if m.hp>0 and i!=b.p.active]
            if len(c)>1: _HOOK["pre"]=pp.clone(b); return c[0]
            return c[0] if c else None
        return quickrep(b)
    return _old(b)
fs.player_replacement=hook
# ---- the position as numbers
class Feat:
    def __init__(s,b):
        s.np,s.nb=len(b.p.mons),len(b.b.mons); s.dim=len(s(b))
    def __call__(s,b,rep=False):
        P=[m.hp/m.maxhp if m.hp>0 else 0.0 for m in b.p.mons]; B=[m.hp/m.maxhp if m.hp>0 else 0.0 for m in b.b.mons]
        x=P+B; x+=[1.0 if h>0 else 0.0 for h in P]; x+=[1.0 if h>0 else 0.0 for h in B]
        ap=[0.0]*s.np; ab=[0.0]*s.nb
        if not rep and P[b.p.active]>0: ap[b.p.active]=1.0
        ab[b.b.active]=1.0; x+=ap; x+=ab
        pair=[0.0]*(s.np*s.nb)
        if not rep and P[b.p.active]>0: pair[b.p.active*s.nb+b.b.active]=1.0
        x+=pair
        for m in b.p.mons: st=m.status; x+=[1.0 if st else 0.0, 1.0 if st in("slp","frz") else 0.0]
        for m in b.b.mons: st=m.status; x+=[1.0 if st else 0.0, 1.0 if st in("slp","frz") else 0.0]
        for m in (b.p.cur(),b.b.cur()):
            g=m.stages; x+=[g[k]/3.0 for k in STAGES]
            x+=[1.0 if m.sub else 0.0,1.0 if m.confused else 0.0,min(m.toxic or 0,6)/6.0,1.0 if m.seeded else 0.0,1.0 if m.yawn else 0.0,1.0 if m.recharge else 0.0, 1.0 if m.choice else 0.0, 1.0 if m.taunt else 0.0, 1.0 if m.encore is not None else 0.0]
            x+=[1.0 if m.item else 0.0]
        for sd in (b.p,b.b):
            x+=[1.0 if v else 0.0 for v in sd.screens.values()]; x+=[min(3,int(v))/2.0 for v in sd.hazards.values()]; x+=[1.0 if sd.tailwind else 0.0,1.0 if sd.web else 0.0]
        w=b.weather; x+=[1.0 if w==k else 0.0 for k in ("rain","sun","sand","hail")]; x+=[min(b.weather_turns or 0,8)/8.0,1.0 if b.trick_room else 0.0]
        for m in b.b.mons: x.append(sum(m.pp.get(v.name,v.pp) for v in m.moves)/max(1,sum(v.pp for v in m.moves)))
        for m in b.p.mons: x.append(sum(m.pp.get(v.name,v.pp) for v in m.moves)/max(1,sum(v.pp for v in m.moves)))
        return x
class Net:
    """Two hidden layers in numpy, trained by Adam on soft targets."""
    def __init__(s,d,h=48,h2=24,seed=0):
        r=np.random.default_rng(seed); s.W=[r.normal(0,1/np.sqrt(d),(d,h)).astype(np.float32),np.zeros(h,np.float32),r.normal(0,1/np.sqrt(h),(h,h2)).astype(np.float32),np.zeros(h2,np.float32),np.zeros(h2,np.float32),np.zeros(1,np.float32)]
        s.m=[np.zeros_like(w) for w in s.W]; s.v=[np.zeros_like(w) for w in s.W]; s.t=0
    def one(s,x):
        a,b,c,d,e,f=s.W; h=x@a; h+=b; np.maximum(h,0,out=h); g=h@c; g+=d; np.maximum(g,0,out=g); z=float(g@e)+float(f[0]); return 1/(1+math.exp(-max(-30,min(30,z))))
    def many(s,X):
        a,b,c,d,e,f=s.W; h=np.maximum(X@a+b,0); g=np.maximum(h@c+d,0); return 1/(1+np.exp(-(g@e+f)))
    def fit(s,X,Y,Wt,epochs=4,bs=256,lr=2e-3,wd=1e-4,rng=None):
        n=len(X); rng=rng or np.random.default_rng(0); L=0
        for ep in range(epochs):
            p=rng.permutation(n); L=0
            for i in range(0,n,bs):
                j=p[i:i+bs]; x=X[j]; y=Y[j]; w=Wt[j]; a,b,c,d,e,f=s.W
                h=np.maximum(x@a+b,0); g=np.maximum(h@c+d,0); q=1/(1+np.exp(-(g@e+f))); r=(q-y)*w/len(j)
                L+=float(np.sum(w*(q-y)**2))
                ge=g.T@r; gf=np.array([r.sum()],np.float32); dg=np.outer(r,e)*(g>0); gc=h.T@dg; gd=dg.sum(0); dh=(dg@c.T)*(h>0); ga=x.T@dh; gb=dh.sum(0)
                s.t+=1
                for k,G in enumerate((ga,gb,gc,gd,ge,gf)):
                    s.m[k]=0.9*s.m[k]+0.1*G; s.v[k]=0.999*s.v[k]+0.001*G*G
                    s.W[k]=(s.W[k]-lr*(s.m[k]/(1-0.9**s.t)/(np.sqrt(s.v[k]/(1-0.999**s.t))+1e-7)+wd*s.W[k])).astype(np.float32)
        return L/n
def share(c,par):
    """Unchanged Pokemon are the parent's own objects, so a stored position holds only what the turn changed."""
    if par is None: return c
    for a,b in ((c.p,par.p),(c.b,par.b)):
        am,bm=a.mons,b.mons
        for i in range(len(am)):
            if am[i] is not bm[i] and am[i].__dict__==bm[i].__dict__: am[i]=bm[i]
    return c
class Node:
    __slots__=("b","acts","rep","n","q","out","N","V","v0","x","ai","draws")
def coarse(b,rep):
    """Positions that share a node: HP in 16ths, PP only where a move is nearly out."""
    k=pp.merge_key(b); return (k,rep)
def coarse2(b,rep):
    def mk(m,act):
        h=0 if m.hp<=0 else 1+(m.hp*(16 if act else 8)-1)//m.maxhp
        k=(h,m.status,m.item is None)
        low=tuple(n for n,v in m.pp.items() if v<=1)
        if low: k+=(low,)
        if act: 
            mk_=pl.mon_key(m); k+=mk_[2:8]+mk_[8:19]+(m.crit_stage,m.bound,m.perish,m.disabled,m.encore)
        elif m.status=="slp": k+=(m.sleep,)
        return k
    def sd(s): return (s.active,tuple(mk(m,i==s.active) for i,m in enumerate(s.mons)),tuple(s.screens.values()),s.tailwind,tuple(s.hazards.values()),s.web,s.wish,s.future)
    return (sd(b.p),sd(b.b),b.weather,b.weather_turns,b.trick_room,rep)
class Search:
    def __init__(s,start,c=0.25,alpha=0.5,kw=1.0,seed=0,fw=0.025,prog=0.15,key=coarse,backup="mix",net=None,feat=None,fpu=0.0,cap=25000,root="ucb",pickby="n",lcb=0.05,gamma=0.996,fresh=0):
        s.fresh=fresh; s.old=([],[],[])
        s.gamma=gamma
        s.root=root; s.pickby=pickby; s.lcb=lcb
        s.rng=random.Random(seed); s.start=start; s.c=c; s.alpha=alpha; s.kw=kw; s.fw=fw; s.prog=prog; s.key=key; s.backup=backup
        s.feat=feat or Feat(start); s.net=net; s.nodes={}; s.sims=0; s.turns=0; s.cap=cap; s.fpu=fpu; s.dep=0
    rep_luck=False
    def result(s,b):
        if not b.p.alive(): return s.prog*(1-pp.foe_left(b))
        return 1.0-s.fw*sum(1 for m in b.p.mons if m.hp<=0)
    def leaf(s,x,b):
        if s.net is None:
            p=sum(m.hp/m.maxhp for m in b.p.mons if m.hp>0); q=sum(m.hp/m.maxhp for m in b.b.mons if m.hp>0); return 0.15+0.7*p/(p+q+1e-9)
        return s.net.one(np.array(x,np.float32))
    def get(s,b,rep,par=None):
        k=s.key(b,rep); nd=s.nodes.get(k)
        if nd is not None: return nd,False
        nd=Node(); nd.b=share(b,par); nd.rep=rep; nd.acts=None; nd.N=0; nd.ai=None; nd.x=s.feat(b,rep); nd.V=nd.v0=s.leaf(nd.x,b); s.nodes[k]=nd; return nd,True
    def open(s,nd):
        b=nd.b
        if nd.rep: nd.acts=[("rep",i) for i,m in enumerate(b.p.mons) if m.hp>0 and i!=b.p.active]
        else: nd.acts=pp.options(b)
        k=len(nd.acts); nd.n=[0]*k; nd.q=[0.0]*k; nd.out=[[] for _ in range(k)]
    def aidist(s,nd,quick):
        if nd.ai is None: nd.ai={}
        kq=tuple(sorted(quick.items())); d=nd.ai.get(kq)
        if d is None:
            c=pp.clone(nd.b); c.quick=quick; d=nd.ai[kq]=pp.ai_distribution(c)
        return d
    def draw(s,nd,i):
        """One new outcome of option i, at the game's odds: a node or a finished value."""
        a=nd.acts[i]; c=pp.clone(nd.b); s.turns+=1
        if a[0]=="rep":
            c.dice,c.rng=pl.RunDice(s.rng,luck="real"),s.rng; fs.switch_in(c,c.p,a[1]); 
        else:
            c.dice,c.rng=pl.RunDice(s.rng,luck="real"),s.rng
            quick={m.key: fs.custap_fires(m,c) or (m.item=="Quick Claw" and s.rng.random()<0.2) for m in (c.p.cur(),c.b.cur())}
            if nd.N>=12 or nd.ai:
                d=s.aidist(nd,dict(quick)); r=s.rng.random(); aa=d[-1][0]
                for x,p in d:
                    r-=p
                    if r<0: aa=x;break
                fightai.record_last_move(c.p.cur()); c.quick=quick
            else:
                c.quick=quick; aa=fightai.choose(c,c.b.cur(),c.p.cur())
            _HOOK["on"]=True; _HOOK["pre"]=None
            try: pl._turn(c,a,aa)
            finally: _HOOK["on"]=False
            if _HOOK["pre"] is not None and c.p.alive():
                c=_HOOK["pre"]; c.dice=c.rng=None; return s.get(c,True,nd.b)
        c.dice=c.rng=None
        if not c.p.alive() or not c.b.alive(): return s.result(c),False
        return s.get(c,False,nd.b)
    def pick(s,nd):
        k=len(nd.acts)
        if k==1: return 0
        L=math.sqrt(nd.N+1); best=-9;bi=0; base=nd.V-s.fpu; rr=s.rng.random
        lg=math.log(nd.N+2)
        for i in range(k):
            n=nd.n[i]
            v=(nd.q[i]+s.c*math.sqrt(lg/n)) if n else base+s.c*math.sqrt(lg)+0.01*rr()
            if v>best: best=v;bi=i
        return bi
    def refresh(s,nd):
        """The node's worth from its options'."""
        tot=sum(nd.n)
        if not tot: return
        if s.backup=="mean": nd.V=(nd.v0+sum(n*q for n,q in zip(nd.n,nd.q)))/(1+tot)
        else:
            j=max(range(len(nd.n)),key=lambda i:nd.n[i]); m=nd.q[j]; mean=(nd.v0+sum(n*q for n,q in zip(nd.n,nd.q)))/(1+tot)
            w=nd.n[j]/(nd.n[j]+4.0); nd.V=w*m+(1-w)*mean
    def sim(s,root,limit=80,force=None):
        path=[]; nd=root; s.sims+=1
        while len(path)<limit:
            if nd.acts is None: s.open(nd)
            i=s.pick(nd) if (force is None or path) else force; outs=nd.out[i]; path.append((nd,i))
            if len(outs)<s.kw*(nd.n[i]+1)**s.alpha:
                ch,new=s.draw(nd,i); outs.append(ch)
                if new or not isinstance(ch,Node): break
            else: ch=outs[s.rng.randrange(len(outs))]
            if not isinstance(ch,Node): break
            nd=ch
        s.dep+=len(path)
        for nd,i in reversed(path):
            outs=nd.out[i]; nd.q[i]=s.gamma*sum(o.V if isinstance(o,Node) else o for o in outs)/len(outs); nd.n[i]+=1; nd.N+=1; s.refresh(nd)
    def bank(s):
        s.old=s.harvest()
    def harvest(s,lo=6):
        X,Y,W=s.old; s.old=([],[],[])
        for nd in s.nodes.values():
            if nd.N>=lo: X.append(nd.x);Y.append(nd.V);W.append(min(1.0,nd.N/30))
        return X,Y,W
    def choose(s,nd):
        k=range(len(nd.acts))
        if s.pickby=="n": return max(k,key=lambda i:(nd.n[i],nd.q[i]))
        top=max(nd.n); return max(k,key=lambda i:nd.q[i]-s.lcb/math.sqrt(nd.n[i]) if nd.n[i] else -9)
    def halve(s,nd,K):
        """The root's budget shared evenly, the worse half of the options dropped each round."""
        al=list(range(len(nd.acts))); R=max(1,math.ceil(math.log2(len(al)))); left=K
        for r in range(R):
            per=max(1,K//(R*len(al)))
            for _ in range(per):
                for i in al:
                    if left>0: s.sim(nd,force=i); left-=1
            al.sort(key=lambda i:-nd.q[i]); al=al[:max(1,(len(al)+1)//2)]
            if len(al)==1: break
        while left>0: s.sim(nd,force=al[0]); left-=1
        return al[0]
def play(S,b0,seed,K,luck="real",temp=0,record=None,adapt=None,wild=0):
    """One real fight on its own dice; K simulations a decision, every one kept in S."""
    rng=random.Random(seed); b=pp.clone(b0); b.dice=pl.RunDice(rng,luck=luck); b.rng=rng; t=time.process_time(); visited=[]; ix=[]; at=[]; notes=[]; luck_=[0.0]; exp=[None]
    def settle(b,rep):
        """Luck so far: what each turn's dice gave over what its option was worth beforehand."""
        if exp[0] is None: return
        v=S.result(b) if (not b.p.alive() or not b.b.alive()) else S.leaf(S.feat(b,rep),b)
        luck_[0]+=v-exp[0]; exp[0]=None
    def expect(nd,i):
        o=[S.draw(nd,i)[0] for _ in range(S.fresh)] if S.fresh else (nd.out[i] if nd.out else None); exp[0]=(sum((x.v0 if isinstance(x,Node) else x) for x in o)/len(o)) if o else None
    def think(b,rep):
        nd,_=S.get(b if False else pp.clone(b),rep)
        if nd.acts is None: S.open(nd)
        if len(nd.acts)>1:
            todo=K if adapt is None else max(K//8,K-int(adapt*nd.N))
            if S.root=="sh": i=S.halve(nd,todo)
            else:
                for _ in range(todo): S.sim(nd)
                i=S.choose(nd)
        else: i=0
        if len(visited)<wild: i=S.rng.randrange(len(nd.acts))
        elif temp and len(nd.acts)>1 and S.rng.random()<temp:
            w=[n+0.1 for n in nd.n]; i=S.rng.choices(range(len(w)),w)[0]
        visited.append(nd); ix.append(i); at.append((b.turn,luck_[0])); return nd,i
    def real_rep(b_):
        c=[i for i,m in enumerate(b_.p.mons) if m.hp>0 and i!=b_.p.active]
        if len(c)<=1: return c[0] if c else None
        if b_.p.cur().hp>0 or (b_.b.alive() and b_.b.cur().hp<=0): return quickrep(b_)
        d,r=b_.dice,b_.rng; settle(b_,True); fs.player_replacement=hook; nd,i=think(b_,True); b_.dice,b_.rng=d,r; expect(nd,i) if S.rep_luck else None; fs.player_replacement=real_rep; return nd.acts[i][1]
    while b.turn<150 and b.p.alive() and b.b.alive():
        if len(S.nodes)>S.cap: S.bank(); S.nodes.clear()
        d=b.dice; fs.player_replacement=hook; nd,i=think(b,False); b.dice=d
        a=nd.acts[i]; notes.append((b.turn,b.p.cur().species,a[1].name if a[0]=="move" else "->"+b.p.mons[a[1]].species,nd.n[i],nd.N,round(nd.q[i],3)))
        # bind the option to the real battle's own moves
        expect(nd,i); fs.player_replacement=real_rep
        try: pp.real_turn(b,a,rng)
        finally: fs.player_replacement=hook
        settle(b,False)
    dead=sum(1 for m in b.p.mons if m.hp<=0); won=bool(b.p.alive()) and not b.b.alive()
    return dict(won=won,deaths=dead,turns=b.turn,cpu=time.process_time()-t,notes=notes,visited=visited,ix=ix,at=at,luck=luck_[0],z=S.result(b) if (won or not b.p.alive()) else 0.1)

def learn(start,rounds,games,K,cfg,seed=0,temp=0.25,zmix=0.5,log=None,h=48,net=None,keep=60000,lim=1e9,data=None):
    """Rounds of practice fights: the search's own values, and how its fights ended, teach the leaf value for the next round."""
    f=Feat(start); X,Y,W=data or ([],[],[]); t0=time.process_time(); g=0
    for r in range(rounds):
        S=Search(start,net=net,feat=f,seed=seed*1000+r,**cfg); w=d=n=0
        while n<games and time.process_time()-t0<lim:
            p=play(S,start,10**6+seed*10**5+g,K,temp=temp); g+=1; n+=1; w+=p["won"]; d+=p["deaths"]
            for nd in p["visited"]: X.append(nd.x);Y.append(zmix*p["z"]+(1-zmix)*nd.V);W.append(1.0)
        a,b_,c=S.harvest(); X+=a;Y+=b_;W+=c; del X[:-keep],Y[:-keep],W[:-keep]
        XX=np.array(X,np.float32);YY=np.array(Y,np.float32);WW=np.array(W,np.float32)
        net=net or Net(XX.shape[1],h=h,seed=seed); L=net.fit(XX,YY,WW,epochs=6 if r else 15,rng=np.random.default_rng(seed*100+r))
        if log: print(f"  round {r}: {w}/{n} won, {d/max(1,n):.2f} faints, {len(X)} positions, err {math.sqrt(L):.3f}, {time.process_time()-t0:.0f}s",file=log,flush=True)
        if time.process_time()-t0>=lim: break
    return net,f,time.process_time()-t0

def scatter(start,rng,foes,mine=None):
    """A made-up later position: some of each side down, the rest worn at random."""
    b=pp.clone(start); np_,nb=len(b.p.mons),len(b.b.mons)
    fo=rng.sample(range(nb),foes); mine=mine or rng.randint(1,np_); me=rng.sample(range(np_),mine)
    for sd,al in ((b.p,me),(b.b,fo)):
        for i,m in enumerate(sd.mons):
            if i not in al: m.hp=0
            elif rng.random()<0.6: m.hp=max(1,int(m.maxhp*rng.uniform(0.1,1.0)))
        sd.active=rng.choice(al)
    b.turn=1+rng.randrange(20)
    return b
def backwards(start,per,K,cfg,seed=0,h=48,log=None,keep=60000,net=None,data=None):
    """The endgame first: positions with one foe left, then two, up to all, each stage's leaves valued by the stage before."""
    f=Feat(start); rng=random.Random(seed); X,Y,W=data or ([],[],[]); t0=time.process_time()
    for foes in range(1,len(start.b.mons)+1):
        S=Search(start,net=net,feat=f,seed=seed*77+foes,**cfg); vs=[]
        for j in range(per):
            b=scatter(start,rng,foes); b.dice=b.rng=None; nd,_=S.get(b,False)
            for _ in range(K): S.sim(nd)
            vs.append(nd.V)
            if len(S.nodes)>S.cap: a,b_,c=S.harvest(); X+=a;Y+=b_;W+=c; S.nodes.clear()
        a,b_,c=S.harvest(); X+=a;Y+=b_;W+=c; del X[:-keep],Y[:-keep],W[:-keep]
        XX=np.array(X,np.float32);YY=np.array(Y,np.float32);WW=np.array(W,np.float32)
        net=net or Net(XX.shape[1],h=h,seed=seed); L=net.fit(XX,YY,WW,epochs=12 if foes<3 else 6,rng=np.random.default_rng(seed*100+foes))
        if log: print(f"  {foes} foes: mean {np.mean(vs):.3f}, {len(X)} positions, err {math.sqrt(L):.3f}, {time.process_time()-t0:.0f}s, us/sim {1e6*(time.process_time()-t0)/max(1,S.sims):.0f}",file=log,flush=True)
    return net,f,time.process_time()-t0

def ends(p,gamma):
    """For each decision of a fight, how it ended from there with the dice's luck after it taken out."""
    T=p["turns"]; return [min(1.0,max(0.0,p["z"]*gamma**(T-t)-(p["luck"]-l))) for t,l in p["at"]]
def learn2(start,rounds,games,K,cfg,seed=0,temp=0.15,zmix=0.7,vw=3.0,hw=0.5,log=None,h=48,net=None,keep=60000,data=None,ep=5,avg=0.5,own=0,lr=2e-3,lr2=None,hd=1.0):
    """learn(), with each decision taught by its own luck-corrected ending, and the player using a running average of the networks."""
    f=Feat(start); D=data or ([],[],[]); X,Y,W=D; VX,VY=[],[]; HG=[];HW=[]; t0=time.process_time(); g=0; import copy
    slow=copy.deepcopy(net); gamma=cfg.get("gamma",0.996)
    for r in range(rounds):
        S=Search(start,net=slow,feat=f,seed=seed*1000+r,**cfg); w=d=0; pred=[];got=[]
        for _ in range(games):
            p=play(S,start,10**6+seed*10**5+g,K,temp=temp); g+=1; w+=p["won"]; d+=p["deaths"]; e=ends(p,gamma); pred.append(p["visited"][0].V); got.append(e[0])
            HG.append(e[0]); HW.append(p['won'])
            for nd,z in zip(p["visited"],e): VX.append(nd.x);VY.append(zmix*z+(1-zmix)*nd.V)
        a,b_,c=S.harvest(); X+=a;Y+=b_;W+=c; del X[:-keep],Y[:-keep],W[:-keep]; del VX[:-12000],VY[:-12000]
        XX=np.array(X+VX,np.float32);YY=np.array(Y+VY,np.float32);WW=np.concatenate([hw*np.array(W,np.float32),np.full(len(VX),vw,np.float32)])
        net=net or Net(XX.shape[1],h=h,seed=seed); L=net.fit(XX,YY,WW,epochs=ep,lr=lr if lr2 is None else lr*(lr2/lr)**(r/max(1,rounds-1)),rng=np.random.default_rng(seed*100+r)); W[:]=[hd*x for x in W]
        if slow is None: slow=copy.deepcopy(net)
        else: slow.W=[avg*a+(1-avg)*b for a,b in zip(slow.W,net.W)]
        if log: print(f"  round {r}: {w}/{games} won, {d/games:.2f} faints, opening said {np.mean(pred):.3f} got {np.mean(got):.3f}, {len(X)}+{len(VX)} positions, err {math.sqrt(L):.3f}, {time.process_time()-t0:.0f}s",file=log,flush=True)
    if log: print(f'  last half: got {np.mean(HG[len(HG)//2:]):.3f} won {np.mean(HW[len(HW)//2:]):.3f}',file=log,flush=True)
    return slow,f,time.process_time()-t0
def learn3(start,rounds,games,K,cfg,seed=0,temp=0.15,zmix=0.7,vw=3.0,hw=0.5,log=None,h=48,net=None,keep=60000,data=None,ep=5,avg=0.5,own=0,keepbest=4,trial=24,lr=2e-3,lr2=None,hd=1.0):
    """learn(), with each decision taught by its own luck-corrected ending, and the player using a running average of the networks."""
    f=Feat(start); D=data or ([],[],[]); X,Y,W=D; VX,VY=[],[]; HG=[];HW=[]; C=[]; t0=time.process_time(); g=0; import copy
    slow=copy.deepcopy(net); gamma=cfg.get("gamma",0.996)
    for r in range(rounds):
        S=Search(start,net=slow,feat=f,seed=seed*1000+r,**cfg); w=d=0; pred=[];got=[]; use=copy.deepcopy(slow)
        for _ in range(games):
            p=play(S,start,10**6+seed*10**5+g,K,temp=temp); g+=1; w+=p["won"]; d+=p["deaths"]; e=ends(p,gamma); pred.append(p["visited"][0].V); got.append(e[0])
            HG.append(e[0]); HW.append(p['won'])
            for nd,z in zip(p["visited"],e): VX.append(nd.x);VY.append(zmix*z+(1-zmix)*nd.V)
        C.append((float(np.mean(got)),r,use)); a,b_,c=S.harvest(); X+=a;Y+=b_;W+=c; del X[:-keep],Y[:-keep],W[:-keep]; del VX[:-12000],VY[:-12000]
        XX=np.array(X+VX,np.float32);YY=np.array(Y+VY,np.float32);WW=np.concatenate([hw*np.array(W,np.float32),np.full(len(VX),vw,np.float32)])
        net=net or Net(XX.shape[1],h=h,seed=seed); L=net.fit(XX,YY,WW,epochs=ep,lr=lr if lr2 is None else lr*(lr2/lr)**(r/max(1,rounds-1)),rng=np.random.default_rng(seed*100+r)); W[:]=[hd*x for x in W]
        if slow is None: slow=copy.deepcopy(net)
        else: slow.W=[avg*a+(1-avg)*b for a,b in zip(slow.W,net.W)]
        if log: print(f"  round {r}: {w}/{games} won, {d/games:.2f} faints, opening said {np.mean(pred):.3f} got {np.mean(got):.3f}, {len(X)}+{len(VX)} positions, err {math.sqrt(L):.3f}, {time.process_time()-t0:.0f}s",file=log,flush=True)
    C=sorted(C,key=lambda c:-c[0])[:keepbest-1]+[(0,rounds,slow)]; best=None
    for g_,r,n_ in C:
        S=Search(start,net=n_,feat=f,seed=7,**cfg); e=[]; w=0
        for i in range(trial): p=play(S,start,5*10**6+i,max(K,64)); w+=p["won"]; e.append(p["z"]-p["luck"])
        if log: print(f"  trial of round {r}'s value: {w}/{trial} won, worth {np.mean(e):.3f}",file=log,flush=True)
        if best is None or np.mean(e)>best[0]: best=(float(np.mean(e)),n_)
    slow=best[1]
    if log: print(f'  last half: got {np.mean(HG[len(HG)//2:]):.3f} won {np.mean(HW[len(HW)//2:]):.3f}',file=log,flush=True)
    return slow,f,time.process_time()-t0
def learn4(start,rounds,games,K,cfg,seed=0,temp=0.15,zmix=0.7,vw=3.0,hw=0.5,log=None,h=48,net=None,keep=60000,data=None,ep=5,avg=0.5,own=0,keepbest=4,trial=24,wildp=0.5,wildn=4,lr=2e-3,lr2=None,hd=1.0):
    """learn(), with each decision taught by its own luck-corrected ending, and the player using a running average of the networks."""
    f=Feat(start); D=data or ([],[],[]); X,Y,W=D; VX,VY=[],[]; HG=[];HW=[]; C=[]; t0=time.process_time(); g=0; import copy
    slow=copy.deepcopy(net); gamma=cfg.get("gamma",0.996)
    for r in range(rounds):
        S=Search(start,net=slow,feat=f,seed=seed*1000+r,**cfg); w=d=m_=0; pred=[];got=[]; use=copy.deepcopy(slow)
        for _ in range(games):
            wl=S.rng.randint(1,wildn) if S.rng.random()<wildp else 0; p=play(S,start,10**6+seed*10**5+g,K,temp=temp,wild=wl); g+=1; e=ends(p,gamma)
            if wl:
                for j,(nd,z) in enumerate(zip(p["visited"],e)): VX.append(nd.x);VY.append(nd.V if j<wl else zmix*z+(1-zmix)*nd.V)
                continue
            w+=p["won"]; d+=p["deaths"]; m_+=1; pred.append(p["visited"][0].V); got.append(e[0])
            HG.append(e[0]); HW.append(p['won'])
            for nd,z in zip(p["visited"],e): VX.append(nd.x);VY.append(zmix*z+(1-zmix)*nd.V)
        C.append((float(np.mean(got)),r,use)); a,b_,c=S.harvest(); X+=a;Y+=b_;W+=c; del X[:-keep],Y[:-keep],W[:-keep]; del VX[:-12000],VY[:-12000]
        XX=np.array(X+VX,np.float32);YY=np.array(Y+VY,np.float32);WW=np.concatenate([hw*np.array(W,np.float32),np.full(len(VX),vw,np.float32)])
        net=net or Net(XX.shape[1],h=h,seed=seed); L=net.fit(XX,YY,WW,epochs=ep,lr=lr if lr2 is None else lr*(lr2/lr)**(r/max(1,rounds-1)),rng=np.random.default_rng(seed*100+r)); W[:]=[hd*x for x in W]
        if slow is None: slow=copy.deepcopy(net)
        else: slow.W=[avg*a+(1-avg)*b for a,b in zip(slow.W,net.W)]
        if log: print(f"  round {r}: {w}/{m_} won, {d/max(1,m_):.2f} faints, opening said {np.mean(pred):.3f} got {np.mean(got):.3f}, {len(X)}+{len(VX)} positions, err {math.sqrt(L):.3f}, {time.process_time()-t0:.0f}s",file=log,flush=True)
    C=sorted(C,key=lambda c:-c[0])[:keepbest-1]+[(0,rounds,slow)]; best=None
    for g_,r,n_ in C:
        S=Search(start,net=n_,feat=f,seed=7,**cfg); e=[]; w=0
        for i in range(trial): p=play(S,start,5*10**6+i,max(K,64)); w+=p["won"]; e.append(p["z"]-p["luck"])
        if log: print(f"  trial of round {r}'s value: {w}/{trial} won, worth {np.mean(e):.3f}",file=log,flush=True)
        if best is None or np.mean(e)>best[0]: best=(float(np.mean(e)),n_)
    slow=best[1]
    if log: print(f'  last half: got {np.mean(HG[len(HG)//2:]):.3f} won {np.mean(HW[len(HW)//2:]):.3f}',file=log,flush=True)
    return slow,f,time.process_time()-t0
class Ens:
    """Several learned values averaged."""
    def __init__(s,nets):
        s.nets=nets
        a=[n.W for n in nets]; s.k=len(nets)
        # stacked side by side as one block-sparse network, so an average costs little more than one
        import numpy as np
        s.A=np.concatenate([w[0] for w in a],1); s.B=np.concatenate([w[1] for w in a]); s.w=a; s.h=[w[0].shape[1] for w in a]
    def one(s,x):
        h=x@s.A; h+=s.B; np.maximum(h,0,out=h); o=0;t=0.0
        for w,k in zip(s.w,s.h):
            g=h[o:o+k]@w[2]; g+=w[3]; np.maximum(g,0,out=g); z=float(g@w[4])+float(w[5][0]); t+=1/(1+math.exp(-max(-30,min(30,z)))); o+=k
        return t/s.k

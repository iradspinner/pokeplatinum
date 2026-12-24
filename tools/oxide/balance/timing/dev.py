"""Moves by trying them where they matter: learn with four moves each, then at the positions the fights really reach try every other move the Pokemon could know, on the same dice,
keep the four that lose least, learn on from there, and repeat. TMs the run has once go to whoever loses most without them."""
import sys
f,bn,base,seed,its=sys.argv[1],sys.argv[2],sys.argv[3],int(sys.argv[4]),int(sys.argv[5]); sys.argv=[sys.argv[0]]
from gl import *; import gl, itertools
RICH=True; old=gl.scatter
def rich(start,rng,foes,mine=None):
    b=old(start,rng,foes,mine) if mine else old(start,rng,foes)
    for sd,p,q in((b.b,.22,.25),(b.p,.1,.15)):
        for m in sd.mons:
            if m.hp>0 and rng.random()<p:
                s=rng.choice(("brn","par","psn","tox","tox","slp"))
                if fs.can_status(b,m,s): m.status=s; m.toxic=rng.randint(0,3) if s=="tox" else m.toxic; m.sleep=2 if s=="slp" else m.sleep
        if rng.random()<q: sd.hazards["rocks"]=1
        if rng.random()<q: sd.hazards["spikes"]=rng.randint(1,3)
        if rng.random()<q: sd.hazards["tspikes"]=rng.randint(1,2)
        if rng.random()<.1: sd.screens[rng.choice(("Reflect","Light Screen"))]=3
        if rng.random()<.25:
            for k in rng.sample(("atk","def","spa","spd","spe"),2): sd.cur().stages[k]=rng.choice((-2,-1,1,2))
    return b
gl.scatter=rich
st0,T0,_,_,lead=pickle.load(open(f"/tmp/ts/f-{f}.pkl","rb")); st,keys,bk,fl=pickle.load(open(f"/tmp/ts/full-{bn}.pkl","rb")); pp.reset(); nm=lambda k: st["pokemon"][k]["species"]; T=[]
for k in T0:
    c=[q for q in keys if nm(q)==st0["pokemon"][k]["species"]]; want=set(map(str,st0["moves"][k])); T.append(max(c,key=lambda q:(len(want&set(map(str,st["moves"][q]))),len(st["moves"][q]))))
full={k:[m for m in st["moves"][k] if m not in pt.IDLE] for k in T}; log=open(f"/tmp/ts/d-{f}-{base}{seed}.txt","w"); P=lambda *a:print(*a,file=log,flush=True); COP=st.get("copies") or {}
def single(k,m):
    it=st["pokemon"][k]["by_machine"].get(m); return it if it and "_TM" in it and COP.get(it,1)<=1 else None
mine,_,_=pt.matchups(st,T,list(bk))
if base=="table":
    cur={}; used=set()
    for k in T:
        keep=st["moves"][k]; st["moves"][k]=[m for m in full[k] if not single(k,m) or single(k,m) not in used]
        cur[k]=pt.pick_moves(st,k,list(bk),{q:v for q,v in mine.items() if q[0]!=k or q[1] in st["moves"][k]}); st["moves"][k]=keep; used|={single(k,m) for m in cur[k]}-{None}
else: cur={k:[m for m in st0["moves"][q] if m in full[k]] for k,q in zip(T,T0)}
def make(ch):
    s=dict(st); s["moves"]={**st["moves"],**ch}; s["held"]=fs.assign_items(s,T); b=pp.make_battle(s,T,bk,fl,lead); b.dice=b.rng=None; return b
def read(start,net,ft,tag,n=100,sd=3000): return reading(start,ft,net,16,n,log,tag,seed0=sd)
def probe(S,start,n=40,cap=80):
    """{member: [positions]} from n fights as they are really played."""
    pos={k:[] for k in T}; S.fresh=0
    for s in range(n):
        p=play(S,start,7000+s,16); feed(S,p,ends(p,S.gamma))
        for nd in p["visited"]:
            if not nd.rep and nd.acts is not None:
                b=S.ice.thaw(nd.b) if isinstance(nd.b,fz.Fz) else nd.b
                if fightai.forced_choice(b.p.cur()) is None and b.p.cur().choice is None and b.p.cur().encore is None: pos[T[b.p.active]].append((nd,b))
    r=random.Random(seed); return {k:(r.sample(v,cap) if len(v)>cap else v,len(v)/n) for k,v in pos.items()}
def outcomes_(S,b,act,seeds):
    """The value after one turn of this option on each of the given dice."""
    get=S.get; rng=S.rng; out=[]
    def peek(c,rep,par=None):
        nd=S.nodes.get(hash(S.key(c,rep))); return ((nd.V if nd is not None and nd.N>2 else S.net.one(np.array(S.feat(c,rep),np.float32))),False)
    S.get=peek
    try:
        nd=xs.Node(); nd.b=b; nd.rep=False; nd.acts=[act]; nd.N=0; nd.ai=None
        for s in seeds: S.rng=random.Random(s); out.append(S.gamma*xp.SearchP.draw(S,nd,0)[0])
    finally: S.get=get; S.rng=rng
    return out
def withmove(b,name):
    c=pp.clone(b); m=c.p.cur(); mv=fs.move(name)
    if all(x.name!=name for x in m.moves): m.moves=list(m.moves)+[mv]; m.pp[name]=getattr(mv,"pp",10)
    c.rng=random.Random(0); bad=pp.would_fail(c,m,c.b.cur(),mv); c.rng=None; return None if bad or m.pp.get(name,1)<=0 or (m.taunt and mv.cat=="Status") else (c,("move",mv))
def pickset(S,pos,cur):
    ranks={}
    for k in T:
        ps,freq=pos[k]; 
        if len(ps)<4: ranks[k]=[(0.0,list(cur[k]))]; P("  ",nm(k),"hardly out: kept"); continue
        cand=[m for m in full[k] if m not in cur[k]]; r=random.Random(1); sub=ps if len(ps)<=36 else r.sample(ps,36); adv={m:0.0 for m in cand}
        for j,(nd,b) in enumerate(sub):
            v=max([q for q,n in zip(nd.q,nd.n) if n],default=nd.V)
            for m in cand:
                w=withmove(b,m)
                if w: adv[m]+=max(-0.05,outcomes_(S,w[0],w[1],[j*31+7])[0]-v)
        top=sorted(cand,key=lambda m:-adv[m])[:14]+list(cur[k]); Q=np.full((len(ps),len(top),4),np.nan); W=np.full((len(ps),4),-1.0)
        for j,(nd,b) in enumerate(ps):
            sd=[j*97+i for i in range(4)]
            for i,m in enumerate(top):
                w=withmove(b,m)
                if w: Q[j,i]=outcomes_(S,w[0],w[1],sd)
            sw=sorted([(q,a) for q,n,a in zip(nd.q,nd.n,nd.acts) if n and a[0]=="switch"],key=lambda x:-x[0])[:2]
            for q,a in sw:
                o=np.array(outcomes_(S,b,a,sd))
                if o.mean()>W[j].mean(): W[j]=o
        A=np.concatenate([Q,W[:,None,:]],1); base_=np.nanmean(np.where(A<0,np.nan,A),axis=(1,2)); D=A-base_[:,None,None]; D[A<0]=np.nan; glob=np.nan_to_num(np.nanmean(D,axis=(0,2)),nan=-.3)
        def score(h): m=np.nanmean(D[:,:,h],-1); return np.where(np.isnan(m),-9,(2*np.nan_to_num(m)+1.0*glob[None])/3)
        import warnings; warnings.filterwarnings("ignore")
        sA,sB=score([0,1]),score([2,3]); vA,vB=np.nan_to_num(np.nanmean(D[:,:,[0,1]],-1),nan=-1),np.nan_to_num(np.nanmean(D[:,:,[2,3]],-1),nan=-1); J=np.arange(len(ps)); z=len(top); sets=[]
        for c in itertools.combinations(range(z),min(4,z)):
            c=list(c)+[z]; a=np.array(c)[sA[:,c].argmax(1)]; b=np.array(c)[sB[:,c].argmax(1)]; sets.append((freq*float((vB[J,a]+vA[J,b]).mean()/2),[top[i] for i in c[:-1]]))
        sets.sort(key=lambda x:-x[0]); own=next((v for v,c in sets if set(c)>=set(cur[k])),sets[0][0]); ranks[k]=[(v-own,c) for v,c in sets]
        P("  ",nm(k),f"{freq:.1f} choices a fight; best",sets[0][1],f"+{sets[0][0]-own:.3f} over",cur[k])
    pick={k:0 for k in ranks}
    for _ in range(80):
        own=collections.defaultdict(list)
        for k,i in pick.items():
            for m in ranks[k][i][1]:
                if single(k,m): own[single(k,m)].append(k)
        cl=[(it,v) for it,v in own.items() if len(v)>1]
        if not cl: break
        it,v=cl[0]; nx={k:next((j for j in range(pick[k],len(ranks[k])) if not any(single(k,m)==it for m in ranks[k][j][1])),None) for k in v}; loss={k:9 if nx[k] is None else ranks[k][pick[k]][0]-ranks[k][nx[k]][0] for k in v}; keep=max(v,key=lambda k:loss[k])
        for k in v:
            if k!=keep: pick[k]=nx[k] if nx[k] is not None else pick[k]
    new={k:ranks[k][i][1] for k,i in pick.items()}
    price={}
    for k in T:
        for m in new[k]:
            if single(k,m): j=next((j for j in range(len(ranks[k])) if m not in ranks[k][j][1]),None); price[(nm(k),m)]=round(ranks[k][pick[k]][0]-ranks[k][j][0],3) if j is not None else None
    return new,sum(ranks[k][i][0] for k,i in pick.items()),price,ranks
if __name__=="__main__":
    T1=time.process_time(); start=make(cur); P("START",{nm(k):v for k,v in cur.items()}); net,ft,S,t=learn_graph(start,seed=seed,R=8,ret=1,log=log); P(f"learned in {t:.0f}s"); read(start,net,ft,"start")
    for it in range(its):
        t=time.process_time(); pos=probe(S,start); new,gain,price,ranks=pickset(S,pos,cur); P(f"ROUND {it}: promised +{gain:.3f}, tried in {time.process_time()-t:.0f}s",{nm(k):v for k,v in new.items()}); P("  TM prices",price)
        cur=new; start=make(cur); n0=net; n0.t=0; n0.m=[np.zeros_like(w) for w in n0.W]; n0.v=[np.zeros_like(w) for w in n0.W]
        net,ft,S,t=learn_graph(start,seed=seed+100*(it+1),per=30,R=5,ret=1,log=log,net=n0,H=xp.H0,lr=1e-3); P(f"learned on in {t:.0f}s"); read(start,net,ft,f"after {it}")
        json.dump({nm(k):v for k,v in cur.items()},open(f"/tmp/ts/d-{f}-{base}{seed}.json","w")); pickle.dump((net,xp.H0,cur,ranks),open(f"/tmp/ts/d-{f}-{base}{seed}.pkl","wb"))
    P(f"DONE {time.process_time()-T1:.0f}s")

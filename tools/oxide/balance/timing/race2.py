"""Choosing the six with no practice at all: the shared network plays every candidate on the same dice, the weak ones drop out, the strong ones breed by swapping one member."""
import sys
slug,box,wf,secs,seed,tag=sys.argv[1],sys.argv[2],sys.argv[3],float(sys.argv[4]),int(sys.argv[5]),sys.argv[6]; sys.argv=[sys.argv[0]]
from gl import *; import xf; from unet import *
st,keys,bk,fl,sixes,sc,M,mv=pickle.load(open(f"/tmp/ts/b-{slug}-{box}.pkl","rb")); pp.reset(); W=[pickle.load(open(f"/tmp/ts/{w}.pkl","rb")) for w in wf.split("+")]; log=open(f"/tmp/ts/r2-{slug}-{box}-{tag}.txt","w"); P=lambda *a:print(*a,file=log,flush=True)
for k in keys: st["moves"][k]=mv[k]
xs.Feat=xf.Feat2; sl=pt.Slots(st,keys,M); C={}; rng=random.Random(seed); T0=time.process_time(); names={k:pt.member_name(st["pokemon"][k]) for k in keys}
class Cand:
    def __init__(s,T):
        s.T=tuple(T); s.st=dict(st); s.st["held"]=fs.assign_items(st,s.T); xf.table(st,list(s.T),bk); s.tab=dict(xf.TAB); s.u=UNet(W,s.tab["D"],s.tab["E"],s.tab["F"],6,len(bk)); s.B=[]
        st["held"]=s.st["held"]
        for l in range(6): b=pp.make_battle(st,list(s.T),bk,fl,l); b.dice=b.rng=None; s.B.append(b)
        s.ft=xf.Feat2(s.B[0]); s.z=[]; s.w=0; s.d=0; s.H={}; s.lead=collections.Counter(); s.S=None
    def play(s,n,K=12):
        xf.TAB.update(s.tab); xp.H0=s.H; S=xp.SearchP(s.B[0],net=s.u,feat=s.ft,seed=1,c=0.06,pickby="q",fresh=0)
        for i in range(len(s.z),n):
            nds=[S.get(pp.clone(b),False)[0] for b in s.B]; N=[1]*6
            for _ in range(24): t=math.log(sum(N)+1); j=max(range(6),key=lambda j:nds[j].V+0.06*math.sqrt(t/N[j])); S.sim(nds[j]); N[j]+=1
            l=max(range(6),key=lambda j:nds[j].V-0.05/math.sqrt(N[j])); p=play(S,s.B[l],40000+i,K); s.z.append(p["z"]); s.w+=p["won"]; s.d+=p["deaths"]; s.lead[l]+=1
        s.H=xp.H0; return s
    def m(s): return float(np.mean(s.z))
def ok(T): return len(set(T))==6 and T not in C
def add(T):
    T=tuple(sorted(T,key=keys.index))
    if ok(T): C[T]=Cand(T)
    return T in C
for T in sixes: add(T)
P("start",len(C),f"{time.process_time()-T0:.0f}s"); g=0; tl=lambda: time.process_time()-T0
def halve(pool,sched):
    for n,keep in sched:
        for c in pool: c.play(n)
        pool=sorted(pool,key=lambda c:-c.m())[:keep]
    return pool
par=halve(list(C.values()),[(4,16),(10,8)]); P("round 0 best",[round(c.m(),2) for c in par],f"{tl():.0f}s")
while g<int(secs):
    g+=1; new=[]; rate=collections.defaultdict(list)
    for c in C.values():
        for k in c.T: rate[k].append(c.m())
    good={k:np.mean(v) for k,v in rate.items()}
    for _ in range(400):
        if len(new)>=20: break
        c=rng.choice(par[:6]); i=rng.randrange(6); k=rng.choice(sl.slots) if rng.random()<.6 else sl.slot_of[rng.choice(sorted(good,key=lambda q:-good[q])[:20])]
        mem=[sl.slot_of[x] for j,x in enumerate(c.T) if j!=i]
        if k in mem or k==sl.slot_of[c.T[i]]: continue
        T=tuple(sorted(sl.team(mem+[k]),key=keys.index)); bad=pt.overspent(st,[sl.cost[x] for x in T])
        if ok(T) and not bad: C[T]=Cand(T); new.append(C[T])
    par=halve(par+halve(new,[(4,10),(10,6)]),[(16+4*g,8)]); b=par[0]; P(f"gen {g}: {len(C)} sixes, best {b.m():.3f} over {len(b.z)}",[names[k] for k in b.T],f"{tl():.0f}s")
par=halve(par,[(48,3),(80,1)]); b=par[0]; P("WINNER",[names[k] for k in b.T],b.T,f"lead {names[b.T[b.lead.most_common(1)[0][0]]]} won {b.w}/{len(b.z)} faints {b.d/len(b.z):.2f} worth {b.m():.3f}, {len(C)} sixes, {sum(len(c.z) for c in C.values())} fights, {tl():.0f}s"); pickle.dump((b.T,b.lead.most_common(1)[0][0],[(c.T,c.m(),len(c.z)) for c in C.values()]),open(f"/tmp/ts/r2-{slug}-{box}-{tag}.pkl","wb"))

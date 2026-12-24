"""Moves by play with the shared network and no practice: propose swaps from the positions reached, then keep only swaps that win more over the same dice."""
import sys
f,bn,base,seed,secs,wf=sys.argv[1],sys.argv[2],sys.argv[3],int(sys.argv[4]),float(sys.argv[5]),sys.argv[6]
sys.argv=["dev.py",f,bn,base,str(1000+seed),"0"]
exec(open("/tmp/ts/dev.py").read().split('if __name__=="__main__":')[0])
import xf; from unet import *
W=[pickle.load(open(f"/tmp/ts/{w}.pkl","rb")) for w in wf.split("+")]; log=open(f"/tmp/ts/i-{f}-{base}{seed}.txt","w"); T0c=time.process_time(); H=None
class SG(SearchL): pass
HELD={}; BOOST=(st.get("item_stock") or {})["boosters"]; SITRUS=(st.get("item_stock") or {}).get("Sitrus Berry",0)
def setup(ch,held=None):
    held=HELD if held is None else held
    s=dict(st); s["moves"]={**st["moves"],**ch}; s["held"]=dict(held); slow={k for k,i in held.items() if i=="Macho Brace"}
    if slow: s["speed"]={q:(max(1,n//2) if q[1].split("#")[0] in slow else n) for q,n in st["speed"].items()}
    b=pp.make_battle(s,T,bk,fl,lead); b.dice=b.rng=None; xf.table(s,T,bk); xs.Feat=xf.Feat2; ft=xf.Feat2(b); u=UNet(W,xf.TAB["D"],xf.TAB["E"],xf.TAB["F"],6,len(bk)); return b,ft,u
def fights(ch,sd,n,K=16,held=None):
    b,ft,u=setup(ch,held); xp.H0={}; S=xp.SearchP(b,net=u,feat=ft,seed=1,c=0.06,pickby="q",fresh=0); r=[play(S,b,s,K) for s in range(sd,sd+n)]; return np.array([p["z"] for p in r]),sum(p["won"] for p in r)
def show(ch): return {nm(k):v for k,v in ch.items()}
HELD=fs.assign_items({**st,"moves":{**st["moves"],**cur}},T)
P("ITEMS",{nm(k):v for k,v in HELD.items()}); P("START",show(cur)); z,w=fights(cur,3000,60); P(f"  READ start won {w}/60 worth {z.mean():.3f}"); rnd=0; sd0=20000; tried=0
while time.process_time()-T0c<secs:
    t=time.process_time(); b,ft,u=setup(cur); xp.H0={}; S=SG(b,net=u,feat=ft,seed=seed+rnd,c=0.06,pickby="q",fresh=0,cap=10**9); S.ice=fz.Ice(b); pos=probe(S,b,n=16,cap=40); oldlog=log; new,gain,price,ranks=pickset(S,pos,cur)
    # single swaps and whole new sets for one member, best promised first, one TM one owner
    used={single(k,m):k for k in T for m in cur[k] if single(k,m)}; C=[]
    for k in T:
        n1=0;n2=0
        for v,c in ranks[k]:
            d=set(c)-set(cur[k])
            if not d or any(single(k,m) and used.get(single(k,m),k)!=k for m in d): continue
            if len(d)==1 and n1<3: C.append((v,k,c));n1+=1
            elif len(d)>1 and n2<1: C.append((v,k,c));n2+=1
            if n1>=3 and n2>=1: break
    C.sort(key=lambda x:-x[0]); C=C[:12]; pt_=time.process_time()-t; sd=sd0+1000*rnd; A={-1:fights(cur,sd,12)[0]}
    for i,(v,k,c) in enumerate(C): A[i]=fights({**cur,k:c},sd,12)[0]
    al=sorted(range(len(C)),key=lambda i:-A[i].mean())[:4]
    for i in [-1]+al: A[i]=np.concatenate([A[i],fights(cur if i<0 else {**cur,C[i][1]:C[i][2]},sd+12,24)[0]])
    al.sort(key=lambda i:-A[i].mean()); tried+=len(C); got=[]
    for i in al:
        d=A[i]-A[-1]
        if d.mean()>0.02 and d.mean()>0.7*d.std()/len(d)**.5:
            ch={**cur,C[i][1]:C[i][2]}
            if got and C[i][1] in [C[j][1] for j in got]: continue
            own=collections.Counter(single(k,m) for k in T for m in ch[k] if single(k,m))
            if own and max(own.values())>1: continue
            cur=ch; got.append(i); P(f"   keep {nm(C[i][1])}: {C[i][2]} {d.mean():+.3f} +- {d.std()/len(d)**.5:.3f}")
    C=[]
    for k in T:
        opts=["Macho Brace"]+(["Sitrus Berry"] if SITRUS else [])+[BOOST[t] for t in dict.fromkeys(fs.move(m).type for m in cur[k] if fs.move(m).damaging()) if t in BOOST]
        for i in dict.fromkeys(opts):
            if i==HELD.get(k): continue
            h=dict(HELD); o=[q for q in T if q!=k and h.get(q)==i and i!="Sitrus Berry"]
            for q in o: h[q]=HELD.get(k)
            h[k]=i; C.append((k,i,h))
    A={-1:fights(cur,sd+500,10)[0]}
    for i,(k,it,h) in enumerate(C): A[i]=fights(cur,sd+500,10,held=h)[0]
    al=sorted(range(len(C)),key=lambda i:-A[i].mean())[:4]
    for i in [-1]+al: A[i]=np.concatenate([A[i],fights(cur,sd+510,26,held=None if i<0 else C[i][2])[0]])
    al.sort(key=lambda i:-A[i].mean()); tried+=len(C); d=A[al[0]]-A[-1]; P("   items tried",len(C),"best",[(nm(C[i][0]),C[i][1],round(float((A[i]-A[-1]).mean()),3)) for i in al])
    if d.mean()>0.02 and d.mean()>0.7*d.std()/len(d)**.5: HELD=C[al[0]][2]; P(f"   hold {nm(C[al[0]][0])}: {C[al[0]][1]} {d.mean():+.3f} +- {d.std()/len(d)**.5:.3f}")
    rnd+=1; z,w=fights(cur,3000,60); P(f"ROUND {rnd}: won {w}/60 worth {z.mean():.3f}, proposals {pt_:.0f}s, {time.process_time()-T0c:.0f}s so far"); json.dump(cur,open(f"/tmp/ts/e-{f}-{base}{seed}.json","w"))
P("END",show(cur))

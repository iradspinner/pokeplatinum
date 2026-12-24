from com import *
f=sys.argv[1]; lo,hi=int(sys.argv[2]),int(sys.argv[3]); B=int(sys.argv[4])
st,T,bk,fl,lead=pickle.load(open(f"/tmp/ts/f-{f}.pkl","rb"))
for s in range(lo,hi):
    t=time.process_time(); r=pp.play(st,T,bk,fl,lead,s,{"budget":B}); 
    open(f"/tmp/ts/base-{f}-{B}.jsonl","a").write(json.dumps(dict(seed=s,won=r["won"],deaths=r["deaths"],turns=r["turns"],cpu=round(time.process_time()-t,1)))+"\n")

from com import *
name=sys.argv[1]; slug,box=name.rsplit("-",1); t=time.time()
s,st,keys,bk,fl=goal(slug,int(box))
pickle.dump((st,keys,bk,fl),open(f"/tmp/ts/full-{name}.pkl","wb")); t1=time.time(); sixes,sc,M,mv=pt.screen(st,keys,bk,top=20)
pickle.dump((st,keys,bk,fl,sixes,sc,M,mv),open(f"/tmp/ts/b-{name}.pkl","wb"))
sl=pt.Slots(st,keys,M)
print(name,"keys",len(keys),"slots",len(sl.slots),"cands",sum(len(v) for v in sl.cands.values()),"built",round(t1-t),"screen",round(time.time()-t1),flush=True)

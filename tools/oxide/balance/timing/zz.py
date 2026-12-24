"""Many fights, one shared player, no practice."""
import sys
wf,tag,K,n,fs_=sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4]),sys.argv[5].split(","); sys.argv=[sys.argv[0]]
from gl import *; import xf; from unet import *
W=[pickle.load(open(f"/tmp/ts/{w}.pkl","rb")) for w in wf.split("+")]; xs.Feat=xf.Feat2
for f in fs_:
    st,T,bk,start=fight(f); xf.table(st,T,bk); u=UNet(W,xf.TAB["D"],xf.TAB["E"],xf.TAB["F"],6,len(bk)); xp.H0={}; log=open(f"/tmp/ts/zz-{f}-{tag}.txt","a"); reading(start,xf.Feat2(start),u,K,n,log,wf)

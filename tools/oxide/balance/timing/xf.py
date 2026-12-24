"""The position's numbers with the damage race spelled out: what each side's best hit does now, who is faster, and who answers whom at the HP left."""
import xs
from xs import *
from tools.oxide.balance import plteam as pt
BASE=xs.Feat; TAB={}
def table(st,T,bk):
    mine,theirs,speed=pt.matchups(st,list(T),list(bk)); f=len(bk)
    D=[[max([mine[(k,n)][j] for n in st["moves"][k] if (k,n) in mine] or [0.0]) for j in range(f)] for k in T]
    E=[[theirs[(e,k)] for e in bk] for k in T]; F=[[1.0 if speed[k]>speed[e] else 0.0 for e in bk] for k in T]
    TAB["D"],TAB["E"],TAB["F"]=D,E,F
class Feat2(BASE):
    def __call__(s,b,rep=False):
        x=BASE.__call__(s,b,rep); D,E,F=TAB["D"],TAB["E"],TAB["F"]; tr=bool(b.trick_room); P=b.p.mons;B=b.b.mons; np_,nb=len(P),len(B); pa=b.p.active; ba=b.b.active
        # the pair in front of each other, at their stages, screens and weather
        u,t=b.p.cur(),b.b.cur(); a=[0.0]*8
        if not rep and u.hp>0 and t.hp>0:
            d=fs.safe_attack(b,u,t)[1]; e=fs.safe_attack(b,t,u)[1]; k1=d/t.hp; k2=e/u.hp
            a=[min(k1,1.5),min(k2,1.5),1.0 if k1>=1 else 0.0,1.0 if k2>=1 else 0.0,1.0 if k1>=0.5 else 0.0,1.0 if k2>=0.5 else 0.0,F[pa][ba] if not tr else 1-F[pa][ba],0.0]
            # hits left to win and to lose the race
            a[7]=max(-1.0,min(1.0,(min(6,math.ceil(1/max(k2,.01)))-min(6,math.ceil(1/max(k1,.01))))/4))
        x+=a
        hp=[m.hp/m.maxhp if m.hp>0 else 0.0 for m in P]; hb=[m.hp/m.maxhp if m.hp>0 else 0.0 for m in B]
        # each enemy left: the best answer among mine still up, at the HP left, and how many of mine live through its best hit
        for j in range(nb):
            if hb[j]<=0: x+=[0.0,0.0,0.0,0.0]; continue
            best=-1.0; sec=-1.0; live=0; ko=0.0
            for i in range(np_):
                if hp[i]<=0: continue
                n=min(6,math.ceil(hb[j]/max(D[i][j],.01))); m=min(6,math.ceil(hp[i]/max(E[i][j],.01))); v=(m-n+(0.5 if (F[i][j]>0)!=tr else -0.5))/6
                if v>best: sec=best;best=v
                elif v>sec: sec=v
                live+=m>1; ko=max(ko,1.0 if n==1 else 0.0)
            x+=[best,sec,live/np_,ko]
        # each of mine against the enemy in front: does it live through a hit coming in, and win from there
        for i in range(np_):
            if hp[i]<=0 or hb[ba]<=0: x+=[0.0,0.0]; continue
            n=min(6,math.ceil(hb[ba]/max(D[i][ba],.01))); m=min(6,math.ceil(hp[i]/max(E[i][ba],.01))); ent=m-(i!=pa); x+=[1.0 if ent>=1 else 0.0,(ent-n)/6]
        return x
xs.Feat=Feat2

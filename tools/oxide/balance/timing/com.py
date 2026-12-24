import os,sys,random,json,time,collections
R=os.environ.get('OXREPO','/home/user/pokeplatinum'); sys.path.insert(0,R); os.chdir(R)
from tools.oxide.balance import data,plgoal3 as g,plplan as pp,plteam as pt,fightsim as fs,perfectline as pl,fightai
from tools.oxide.encounters import linetester as lt
import pickle
def goal(slug,box):
    s=g.setup("none",slug,box)
    return s,*g.fight_state(s["key"],s["built"]["records"],s["stock"],s["v"],slug,s["f"]["split"])
lab=lambda st,T_:[st["pokemon"][k].get("label") or st["pokemon"][k]["species"] for k in T_]

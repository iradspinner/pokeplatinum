"""Stored positions kept small: only what differs from the opening."""
import xs, xp, numpy as np
from xs import pp, fs
class Fz:
    __slots__=("d","p","b")
def diff(d,r): return tuple((k,v) for k,v in d.items() if k not in r or (r[k] is not v and r[k]!=v)) 
class Ice:
    def __init__(s,start): s.r=pp.clone(start); s.sk=("mons",); s.rb={k:v for k,v in s.r.__dict__.items() if k not in("p","b")}
    def side(s,x,r,seen):
        ms=[]
        for m,q in zip(x.mons,r.mons):
            z=seen.get(id(m))
            if z is None: z=seen[id(m)]=diff(m.__dict__,q.__dict__)
            ms.append(z)
        rd=r.__dict__; return (tuple((k,v) for k,v in x.__dict__.items() if k!="mons" and (k not in rd or rd[k]!=v)),tuple(k for k in rd if k not in x.__dict__),ms)
    def freeze(s,b,seen):
        f=Fz(); f.d=tuple((k,v) for k,v in b.__dict__.items() if k not in("p","b","log") and (k not in s.rb or (s.rb[k] is not v and s.rb[k]!=v))); f.p=s.side(b.p,s.r.p,seen); f.b=s.side(b.b,s.r.b,seen); return f
    def thaw(s,f):
        c=fs.Battle.__new__(fs.Battle); c.__dict__.update(s.r.__dict__); c.__dict__.update(f.d); c.log=[]; c.dice=c.rng=None
        for nm in("p","b"):
            r=getattr(s.r,nm); d,gone,ms=getattr(f,nm); o=fs.Side.__new__(fs.Side); o.__dict__.update(r.__dict__)
            for k in gone: o.__dict__.pop(k,None)
            o.__dict__.update(d); L=[]
            for q,z in zip(r.mons,ms):
                m=fs.Mon.__new__(fs.Mon); m.__dict__.update(q.__dict__); m.__dict__.update(z); L.append(m)
            o.mons=L; setattr(c,nm,o)
        return c
class Light:
    """Mixin: thaw on use."""
    ice=None
    def warm(s,nd):
        if type(nd.b) is Fz: nd.b=s.ice.thaw(nd.b)
    def open(s,nd): s.warm(nd); super().open(nd)
    def draw(s,nd,i): s.warm(nd); return super().draw(nd,i)
    def freeze(s):
        if s.ice is None: s.ice=Ice(s.start)
        seen={}
        n=0
        for nd in s.nodes.values():
            if nd.ai is not None and nd.N<12: nd.ai=None
            if type(nd.b) is not Fz: nd.b=s.ice.freeze(nd.b,seen); n+=1
        return n

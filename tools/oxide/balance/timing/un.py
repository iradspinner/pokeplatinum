"""A value that knows no names: every (mine, theirs) pair judged by the damage race between them, pooled, so one network serves every fight."""
import numpy as np, math
def split(X,n,f):
    """The pieces of a Feat2 row that mean the same in every fight."""
    o=0; g={}
    def t(k,w):
        nonlocal o; g[k]=X[:,o:o+w]; o+=w
    t("hp",n);t("hb",f);t("lp",n);t("lb",f);t("ap",n);t("ab",f);t("pair",n*f);t("sp",2*n);t("sb",2*f)
    r=X.shape[1]-8-4*f-2*n; t("mid",r-o-f-n); t("ppb",f);t("ppp",n);t("race",8);t("foe4",4*f);t("me2",2*n); return g
def tens(X,D,E,F,n,f):
    g=split(X,n,f); B=len(X); hp=g["hp"];hb=g["hb"]; mid=g["mid"]; tr=mid[:,-1:]
    d=np.minimum(D[None]/np.maximum(hb[:,None,:],.02),2.0); e=np.minimum(E[None]/np.maximum(hp[:,:,None],.02),2.0); n_=np.minimum(6,np.ceil(1/np.maximum(d,.02)))/6; m_=np.minimum(6,np.ceil(1/np.maximum(e,.02)))/6; s=np.where(tr[:,:,None]>0,1-F[None],np.broadcast_to(F[None],d.shape))
    ones=np.ones((1,n,f),np.float32)
    P=np.stack([d,e,n_,m_,s,m_-n_+(s-.5)/6,(d>=1).astype(np.float32),(e>=1).astype(np.float32)]+[np.broadcast_to(a[:,:,None],d.shape) for a in (hp,g["ap"],g["sp"][:,0::2],g["sp"][:,1::2],g["ppp"])]+[np.broadcast_to(a[:,None,:],d.shape) for a in (hb,g["ab"],g["sb"][:,0::2],g["sb"][:,1::2],g["ppb"])],-1).astype(np.float32)
    al=(g["lp"][:,:,None]*g["lb"][:,None,:]).astype(np.float32)
    G=np.concatenate([mid,g["race"],g["lp"].sum(1,keepdims=True)/6,g["lb"].sum(1,keepdims=True)/6,hp.sum(1,keepdims=True)/6,hb.sum(1,keepdims=True)/6,(g["lp"].sum(1,keepdims=True)-g["lb"].sum(1,keepdims=True))/6],1).astype(np.float32)
    return P,al,G,g["lp"],g["lb"]

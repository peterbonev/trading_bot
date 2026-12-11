"""Offline native capture reader and causal label assembly. Never live inference."""
from dataclasses import dataclass
import math
import numpy as np
from joint_argmax import HORIZONS, purged_block, build_teacher
from arima_teacher import fit_teacher

RATIO_BYTES, OBS_BYTES, REF_BYTES, OUT_BYTES = 17952, 19608, 168, 176
STEPS = (1, 5, 15, 30, 60, 240)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def words(raw, magic, size):
    require(len(raw) == size and raw[:8] == magic, 'record schema/length')
    return np.frombuffer(raw, dtype='<u8', offset=8)


def floats(w):
    a = w.view('<f8').copy()
    require(np.isfinite(a).all() and not np.any(w == 2**63), 'noncanonical float')
    return a


@dataclass(frozen=True)
class Ratios:
    origin: int
    values: np.ndarray
    valid: np.ndarray
    trailing: np.ndarray


def decode_ratios(raw):
    w = words(raw, b'TBRATIO1', RATIO_BYTES)
    t, version, frames, width, count = map(int, w[:5])
    require(t > 0 and (version, frames, width, count) == (1, 6, 55, 1902), 'ratio ABI')
    values, valid = np.zeros((6,55)), np.zeros((6,55), dtype=bool)
    for f, step in enumerate(STEPS):
        start = 5+56*f
        mask = int(w[start])
        require(mask >> 55 == 0 and mask & 1, 'ratio mask')
        valid[f] = [(mask >> i)&1 for i in range(55)]
        values[f] = floats(w[start+1:start+56])
        require(values[f,0] == (t%step)/step and not np.any(values[f,~valid[f]]), 'ratio age/missing')
        for i in (11,12,*range(33,39)):
            require(values[f,i] in (-1,0,1), 'direction flag')
        require(np.isin(values[f,39:48], (0,1)).all(), 'pattern flag')
    trail = floats(w[341:])
    require((trail.reshape(-1,6)[:,2:] >= 0).all(), 'negative trailing magnitude')
    for a in (values,valid,trail):
        a.flags.writeable = False
    return Ratios(t,values,valid,trail)


@dataclass(frozen=True)
class Capture:
    ratios: Ratios
    words: np.ndarray

    @property
    def id(self):
        return int(self.words[0])

    @property
    def now(self):
        return int(self.words[23])


def decode_capture(raw):
    require(len(raw) == OBS_BYTES and raw[:8] == b'TBADOBS1', 'observation schema/length')
    r = decode_ratios(raw[8:8+RATIO_BYTES])
    w = np.frombuffer(raw, dtype='<u8', offset=8+RATIO_BYTES).copy()
    require(all(w[:5]) and int(w[5]) == r.origin and 0 < w[8] <= w[7] < w[5] and w[6] > 0, 'capture identity/cutoff')
    require(int(w[23])//60000 == r.origin and int(w[25])//60000 == r.origin and 0 < w[25] <= w[23] < w[24], 'capture clock')
    require(w[13] <= 1 and w[14] <= 2 and w[19] <= w[20], 'forest metadata')
    score, minimum = floats(w[21:23])
    require(0 <= score <= 1 and minimum >= 0, 'match numeric')
    if w[14]:
        require(0 < w[17] < w[5] and all(w[15:17]) and w[18] > 0 and w[19] > 0 and minimum > 0 and (w[14] != 2 or score == 0), 'known match')
    else:
        require(not any(w[15:20]) and score == minimum == 0, 'unknown match')
    bid,ask,tick,distance,fee,slip = floats(w[26:32])
    require(0 < bid <= ask and tick > 0 and min(distance,fee,slip) >= 0, 'execution context')
    k = floats(w[34:41])
    require(all(w[32:34]) and 0 < k[0] <= k[1] and 0 < k[2] <= k[3] and k[4] > 0 and 0 <= k[5] <= 1 and k[6] > 0, 'proposal policy')
    stage, ok = int(w[42]), int(w[41])
    require(stage <= 2 and ok <= 1 and (not ok or stage == 2), 'trace stage')
    v = floats(w[51:179]).reshape(8,16)
    for mask,row in zip(w[43:51],v):
        mask = int(mask)
        require(mask < 65536 and (stage or not mask) and all(x == 0 for i,x in enumerate(row) if not mask>>i&1), 'expert mask')
    require(stage == 2 or not any(floats(w[179:190])), 'missing logits')
    floats(w[179:190])
    pv = floats(w[198:206])
    if not ok:
        require(not any(w[190:198]) and not any(pv), 'failed proposal payload')
    else:
        require(tuple(w[190:193]) == (w[5],w[6],w[25]) and w[197] == 1, 'proposal identity')
        action,horizon = map(int,w[195:197])
        require(action in (0,1,2), 'action')
        if action == 0:
            require(not horizon and not any(w[193:195]) and not any(pv), 'HOLD payload')
        else:
            require(horizon in HORIZONS and w[23] < w[193] < w[194] <= w[24] and min(pv[:3]) > 0 and (pv[1]<pv[0]<pv[2] if action==1 else pv[2]<pv[0]<pv[1]) and min(pv[3:5])>0 and 0<=pv[5]<=1 and min(pv[6:])>0, 'proposal geometry')
    w.flags.writeable = False
    return Capture(r,w)


def _reference(raw, c):
    w = words(raw,b'TBADREF1',REF_BYTES)
    require(w[0]==c.id and w[1]==c.now and w[2]>0 and w[19]==c.words[1], 'reference identity')
    require(w[4]<=1 and w[7]<=2 and (w[4] or w[7]) and all(x<=1 for x in w[11:16]), 'reference flags')
    v = floats(w[8:11]); errors = floats(w[16:19])
    a,h = map(int,w[5:7])
    require((w[4] and a in (1,2) and h in HORIZONS and min(v)>0 and (v[1]<v[0]<v[2] if a==1 else v[2]<v[0]<v[1])) or (a==h==0 and not any(v)), 'reference geometry')
    require(not w[7] or (c.words[41] and c.words[195]), 'verdict without trade')
    valid = int(bool(w[4] and c.words[41])); equal = int(bool(valid and a==c.words[195])); geom = int(bool(equal and a))
    require(tuple(w[11:16])==(valid,equal,geom,int(bool(geom and h==c.words[196])),geom), 'reference fidelity flags')
    pv = floats(c.words[198:206])
    expected = [1e4*abs(pv[0]/v[0]-1),1e4*abs(abs(pv[0]-pv[1])/pv[0]-abs(v[0]-v[1])/v[0]),1e4*abs(abs(pv[2]-pv[0])/pv[0]-abs(v[2]-v[0])/v[0])] if geom else [0]*3
    require(np.allclose(errors,expected,rtol=1e-10,atol=1e-10), 'reference fidelity values')
    return bytes(raw)


def _outcome(raw,c):
    w=words(raw,b'TBADOUT1',OUT_BYTES)
    require(w[0]==c.id and w[5]<=3 and w[7]<=2 and w[9]<=1 and all(x<=1 for x in w[16:19]) and w[19]<64, 'outcome identity/flags')
    entry,exit,qty,cost,sl,tp=floats(w[10:16]); net=floats(w[20:21])[0]
    if not w[5]:
        require(not any(w[1:7]) and not any(w[8:]) , 'no-execution fields')
    else:
        require(all(w[1:3]) and c.now<=w[3]<w[4] and w[6] in (1,2) and w[8]==1 and min(entry,exit,qty)>0 and min(cost,sl,tp)>=0 and w[16]==1, 'execution fields')
        d=1 if w[6]==1 else -1
        expected=1e4*(d*(exit-entry)-cost)/entry
        require(math.isclose(net,expected,rel_tol=1e-12,abs_tol=1e-12) and w[17]==(net>0), 'realized net')
        consultant = bool(w[5]==1 and c.words[41] and w[6]==c.words[195])
        require(w[18]==consultant, 'execution attribution')
        pv=floats(c.words[198:206])
        protection=bool(w[9] and min(sl,tp)>0 and (sl<entry<tp if d==1 else tp<entry<sl) and (not consultant or (sl==pv[1] and tp==pv[2])))
        flags=(0 if consultant else 1) | (2 if consultant and w[3]>c.words[193] else 0) | (4 if (consultant and w[4]>c.words[194]) or w[4]>c.words[24] else 0) | (8 if w[7]!=2 else 0) | (16 if c.words[11] or c.words[13] else 0) | (0 if protection else 32)
        require(w[19]==flags, 'execution violation flags')
    return bytes(raw)


def join_records(observations,references,outcomes):
    """Strict one-to-zero/one join; missing labels remain None, never HOLD/loss."""
    captures={}
    for raw in observations:
        c=decode_capture(raw);require(c.id not in captures,'duplicate capture');captures[c.id]=c
    joined={i:[c,None,None] for i,c in captures.items()}
    for slot,records,magic,size,validate in ((1,references,b'TBADREF1',REF_BYTES,_reference),(2,outcomes,b'TBADOUT1',OUT_BYTES,_outcome)):
        for raw in records:
            i=int(words(raw,magic,size)[0]);require(i in joined and joined[i][slot] is None,'orphan/duplicate label')
            joined[i][slot]=validate(raw,captures[i])
    return tuple(tuple(joined[i]) for i in sorted(joined))


def expert_input(r):
    return np.concatenate((r.values.ravel(),r.trailing,r.valid.ravel().astype(float)))


def fit_normalizer(train):
    """Training rows only, exclude missing values; zero/constant scale => 1."""
    require(len(train)>0,'empty training fold')
    x=np.stack([expert_input(r) for r in train]);v=np.concatenate((x[:,2232:].astype(bool),np.ones((len(x),1902),bool)),axis=1)
    a=x[:,:2232];count=v.sum(0);mean=np.divide(np.where(v,a,0).sum(0),count,out=np.zeros(2232),where=count>0)
    var=np.divide(np.where(v,a-mean,0).__pow__(2).sum(0),count,out=np.zeros(2232),where=count>0)
    scale=np.where(var>0,np.sqrt(var),1.)
    require(np.isfinite(mean).all() and np.isfinite(scale).all(),'normalizer overflow')
    return mean,scale


def normalize(r,mean,scale):
    mean,scale=np.asarray(mean),np.asarray(scale)
    require(mean.shape==scale.shape==(2232,) and np.isfinite(mean).all() and np.isfinite(scale).all() and (scale>0).all(),'normalizer parameters')
    x=expert_input(r);x[:2232]=(x[:2232]-mean)/scale;x[:330]=np.where(r.valid.ravel(),x[:330],0.)
    require(np.isfinite(x).all(),'normalized overflow');return x

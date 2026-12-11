import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from r93.tick_store import Store, Stream, Page
from r95.candles import build, candles, events, FRAMES
from r98f.frozen import ROW, freeze_side, frozen_rows, candle_digest, canonical, sha, pin, warning_factory, instant, HOUR

ROWS=((1,19999,5),(1,20000,-1),(7,20002,4))
def row_sha(rows):return hashlib.sha256(b''.join(ROW.pack(*r) for r in rows)).hexdigest()

def fixture():
    a=dict(identity=['pepperstone_demo','XAUUSD','gold',0,3*HOUR],candle_sha256='a'*64,calendar_sha256='b'*64,review_sha256='c'*64,decision='OFFLINE_REPLAY_ELIGIBLE')
    ws=[dict(at=instant(i*HOUR).isoformat(),direction=1,state=state,reason='fixture',h1_available=True,h4_available=False) for i,state in enumerate(('STABLE','WEAKENING','REVERSAL_WARNING'),1)]
    return dict(kind='R97_ORACLE_REPLAY1',decision='ORACLE_DIAGNOSTIC_ONLY',live_trading_authorized=False,audit=copy.deepcopy(a),model_sha256='m',warnings=ws),a

def warning(state,d,at,reason):return SimpleNamespace(state=state,direction=d,at=at,reason=reason)
def eligibility(w,at,d,s):
    # Test double: exercises scheduling and callback inputs, not R88 itself.
    if w is None or d!=w.direction:return 0,'STALE_OR_MISSING'
    return {'STABLE':1,'WEAKENING':.5,'REVERSAL_WARNING':0}[w.state],w.state

def factors(o=None,a=None,latency=100):
    if o is None:o,a=fixture()
    return warning_factory(o,a,'m',latency,warning,eligibility)

def signal(t,s='LONG_B'):return SimpleNamespace(at=t,sleeve=s)

class FrozenTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.path=self.root/'frozen.bin'
    def tearDown(self):self.tmp.cleanup()
    def store(self):
        st=Store(self.root/'native',Stream('pepperstone_demo','XAUUSD','bid','gold',10,1))
        st.acquire(0,10,lambda s,a,b:Page(tuple(r for r in ROWS if a<=r[0]<b),False,'a'*64),5)
        return st
    def test_native_pages_preserve_ties_and_volume(self):
        st=self.store();self.assertEqual(freeze_side(st.replay(0,10,5),self.path,0,10,row_sha(ROWS)),3)
        self.assertEqual(list(frozen_rows(self.path,row_sha(ROWS))),list(ROWS))
    def test_native_corruption(self):
        st=self.store();p=st.path(5,10);p.write_bytes(p.read_bytes()[:-1]+b'x')
        with self.assertRaises(ValueError):freeze_side(st.replay(0,10,5),self.path,0,10,row_sha(ROWS))
    def test_missing_native_leaf(self):
        st=self.store();st.path(5,10).unlink()
        with self.assertRaises(FileNotFoundError):freeze_side(st.replay(0,10,5),self.path,0,10,row_sha(ROWS))
    def test_order_pin(self):
        with self.assertRaises(ValueError):freeze_side((ROWS[1],ROWS[0],ROWS[2]),self.path,0,10,row_sha(ROWS))
    def test_volume_pin(self):
        with self.assertRaises(ValueError):freeze_side(((1,19999,6),*ROWS[1:]),self.path,0,10,row_sha(ROWS))
    def test_mutation(self):
        freeze_side(ROWS,self.path,0,10,row_sha(ROWS));self.path.write_bytes(b'changed')
        with self.assertRaises(ValueError):list(frozen_rows(self.path,row_sha(ROWS)))
    def test_three_reads(self):
        freeze_side(ROWS,self.path,0,10,row_sha(ROWS));self.assertEqual([list(frozen_rows(self.path,row_sha(ROWS))) for _ in range(3)],[list(ROWS)]*3)
    def test_no_overwrite(self):
        freeze_side(ROWS,self.path,0,10,row_sha(ROWS))
        with self.assertRaises(FileExistsError):freeze_side(ROWS,self.path,0,10,row_sha(ROWS))
    def test_order_validation(self):
        with self.assertRaises(ValueError):freeze_side(ROWS[::-1],self.path,0,10,row_sha(ROWS[::-1]))
    def test_candle_digest(self):
        h=dict(kind='fixture');r=dict(frame='M1',p=1);raw=canonical(h)+b'\n'+canonical(r)+b'\n'
        raw+=canonical(dict(kind='END',counts={'M1':1,'H1':0},content_sha256=hashlib.sha256(raw).hexdigest()))+b'\n'
        self.assertEqual(candle_digest(h,[r],('M1','H1')),hashlib.sha256(raw).hexdigest())
    def test_json_pin(self):
        self.path.write_bytes(b'{}');self.assertEqual(pin(self.path,sha(self.path)),{})
        with self.assertRaises(ValueError):pin(self.path,'0'*64)

    def test_native_r95_byte_equivalence(self):
        start,end,span=0,120000,60000
        rows={'bid':((1,19999,5),(1,20000,-1),(60001,20001,3)), 'ask':((2,20002,4),(60002,20003,2))}
        paths={s:self.root/(s+'.bin') for s in rows};pins={s:row_sha(r) for s,r in rows.items()}
        for s,rr in rows.items():
            st=Store(self.root/'native',Stream('pepperstone_demo','XAUUSD',s,'gold',10,1))
            st.acquire(start,end,lambda stream,a,b:Page(tuple(r for r in rr if a<=r[0]<b),False,'a'*64),span)
            freeze_side(st.replay(start,end,span),paths[s],start,end,pins[s])
        out=self.root/'candles.jsonl';build(self.root/'native','pepperstone_demo','XAUUSD','gold',start,end,span,1000,out)
        with out.open() as f:h=json.loads(next(f))
        def side(s):return frozen_rows(paths[s],pins[s])
        self.assertEqual(candle_digest(h,candles(side('bid'),side('ask'),start,end,1000,10,False),FRAMES),sha(out))
        expected=list(events(rows['bid'],rows['ask'],start,end,False))
        self.assertEqual([list(events(side('bid'),side('ask'),start,end,False)) for _ in range(3)],[expected]*3)
    def test_paired_sequence_replay(self):
        b=((1,19999,1),(1,20001,2));a=((1,20000,1),(1,20002,2))
        paths=[self.root/'b.bin',self.root/'a.bin'];pins=[row_sha(b),row_sha(a)]
        for rr,p,h in zip((b,a),paths,pins):freeze_side(rr,p,0,10,h)
        self.assertEqual(list(events(frozen_rows(paths[0],pins[0]),frozen_rows(paths[1],pins[1]),0,10,True)),[(1,(19999,),(20000,),False),(1,(20001,),(20002,),False)])

class WarningTests(unittest.TestCase):
    def test_latency_boundary(self):
        f=factors();self.assertEqual(f(signal(HOUR+99),'oracle'),0);self.assertEqual(f(signal(HOUR+100),'oracle'),1)
    def test_no_lookahead(self):
        f=factors();self.assertEqual(f(signal(2*HOUR),'oracle'),1);self.assertEqual(f(signal(2*HOUR+100),'oracle'),.5)
    def test_control(self):
        f=factors();s=signal(2*HOUR+100);self.assertEqual([f(s,a) for a in ('technical','availability_control','oracle')],[1,1,.5])
    def test_regime(self):self.assertEqual(factors()(signal(HOUR+100,'SHORT_B'),'oracle'),0)
    def test_future_mutation(self):
        o,a=fixture();f=factors(o,a);o['warnings'][-1]['state']='STABLE';g=factors(o,a);self.assertEqual(f(signal(2*HOUR+100),'oracle'),g(signal(2*HOUR+100),'oracle'))
    def test_missing_origin(self):
        o,a=fixture();o['warnings'].pop(1)
        with self.assertRaises(ValueError):factors(o,a)
    def test_duplicate_origin(self):
        o,a=fixture();o['warnings'][1]=o['warnings'][0]
        with self.assertRaises(ValueError):factors(o,a)
    def test_missing_final_origin(self):
        o,a=fixture();o['warnings'].pop()
        with self.assertRaises(ValueError):factors(o,a)
    def test_binding(self):
        o,a=fixture();o['audit']['candle_sha256']='bad'
        with self.assertRaises(ValueError):factors(o,a)
    def test_model(self):
        o,a=fixture();o['model_sha256']='wrong'
        with self.assertRaises(ValueError):factors(o,a)
    def test_hold(self):
        o,a=fixture();a['decision']='HOLD'
        with self.assertRaises(ValueError):factors(o,a)
    def test_evidence(self):
        o,a=fixture();o['warnings'][0]['h1_available']=False
        with self.assertRaises(ValueError):factors(o,a)
    def test_latency_required(self):
        with self.assertRaises(ValueError):factors(latency=0)
if __name__=='__main__':unittest.main()

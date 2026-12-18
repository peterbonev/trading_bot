import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from datetime import date
from binance_native_corpus import build,window,file_pin,ROW,MINUTE,DAY
from binance_offline_qualification import HEADER

class Corpus(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.start=(date(2026,1,1)-date(1970,1,1)).days*DAY
        self.end=self.start+120*DAY
        self.cal=dict(identity=11,start=self.start,end=self.end,sessions=[[self.start,self.start+102*60]])
        self.p=dict(schema='TBBINANCECORPUSPLAN01',venue='binance',feed='um_tradfi',settlement='USDT',
                    symbol='XAUUSDT',basis='midpoint',start=self.start,end=self.end,listed_ms=1,max_gap_ms=MINUTE)
        self.p['calendar']=self.save('calendar.json',json.dumps(self.cal))
        for k in ('contract_evidence','calendar_evidence','origin_evidence','cost_evidence'):
            self.p[k]=self.save(k+'.txt','synthetic evidence only')
    def save(self,name,raw):
        p=self.root/name;p.write_text(raw);return dict(path=name,sha256=file_pin(p))
    def archive(self,day,rows):
        p=self.root/('XAUUSDT-bookTicker-2026-01-%02d.zip'%day)
        with zipfile.ZipFile(p,'w',compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr(p.stem+'.csv',','.join(HEADER)+'\n'+'\n'.join(rows)+'\n')
        return dict(path=p.name,sha256=file_pin(p))
    def fixture(self,skip=None,repeat_id=False):
        refs=[]
        for day in range(1,6):
            rows=[]
            for i in range((day-1)*DAY,min(day*DAY,102*60)):
                if i==skip:continue
                t=(self.start+i)*MINUTE
                uid=i+1 if not repeat_id or day!=2 else i-DAY+1
                rows.append(f'{uid},100.01,2.50,100.02,3.75,{t},{t}')
            refs.append(self.archive(day,rows))
        self.p['archives']=refs
    def run_plan(self):
        self.save('plan.json',json.dumps(self.p));return build(self.root/'plan.json',self.root/'out')
    def test_native_wire_and_sidecar(self):
        self.fixture();r=self.run_plan();self.assertEqual(r['h1']['paired_h1'],102)
        self.assertEqual(r['status'],'DIAGNOSTIC_STREAM_PASS_PROVENANCE_HOLD')
        self.assertFalse(r['training_qualified'])
        out=self.root/'out';raw=(out/'quotes.tbq').read_bytes()
        self.assertEqual(raw[:8],b'TBQSEQ01');self.assertEqual(len(raw),8+102*60*32)
        self.assertEqual(ROW.unpack_from(raw,8),(1,self.start*MINUTE,100.01,100.02))
        ev=(out/'quotes.evidence.jsonl');line=json.loads(ev.read_text().splitlines()[0])
        self.assertEqual((line['bid_qty'],line['ask_qty'],line['update_id']),('2.50','3.75',1))
        self.assertEqual(file_pin(ev),r['corpus']['quote_evidence_sha256'])
    def test_rebuild_evidence(self):
        from binance_parity_campaign import verify_bundle
        self.fixture();self.run_plan()
        out=self.root/'out'
        self.assertEqual(verify_bundle(self.root/'plan.json',out)['h1']['paired_h1'],102)
        with (out/'quotes.evidence.jsonl').open('ab') as f:f.write(b'corrupt')
        with self.assertRaises(ValueError):verify_bundle(self.root/'plan.json',out)
    def test_missing_minute(self):
        self.fixture(skip=20);r=self.run_plan();self.assertEqual(r['status'],'HOLD')
        self.assertEqual(r['corpus']['coverage']['missing_open_minutes'],1)
        self.assertFalse((self.root/'out'/'quotes.tbq').exists())
    def test_cross_archive_id(self):
        self.fixture(repeat_id=True)
        with self.assertRaises(ValueError):self.run_plan()
        self.assertFalse((self.root/'out').exists())
    def test_checksum(self):
        self.fixture();self.p['archives'][0]['sha256']='0'*64
        with self.assertRaises(ValueError):self.run_plan()
    def test_wrong_namespace(self):
        self.fixture();self.p['symbol']='XAUUSD'
        with self.assertRaises(ValueError):self.run_plan()
    def test_month_window(self):
        a,b=window(Path('XAUUSDT-bookTicker-2028-02.zip'),'XAUUSDT')
        self.assertEqual(b-a,29*DAY*MINUTE)

if __name__=='__main__':unittest.main()

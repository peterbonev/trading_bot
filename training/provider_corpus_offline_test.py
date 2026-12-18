"""Synthetic integration fixtures; not real archive or market evidence."""
import datetime as dt
import json
import lzma
from pathlib import Path
import struct
import tempfile
import unittest

from anonymous_acquisition import plan
from archive_receipt_review import canonical,sha
from provider_corpus_offline import run
from anonymous_stream import records


class Test(unittest.TestCase):
    def make(self,root,hours=101):
        start=int(dt.datetime(2024,1,2,tzinfo=dt.timezone.utc).timestamp())//60
        end=start+120*1440
        def put(name,data):
            (root/name).write_bytes(data)
            return name
        evidence=b'synthetic review fixture; not market evidence'
        put('evidence',evidence)
        profile=dict(provider='dukascopy',symbol='EURUSD',divisor=100000,
                     evidence_sha256=sha(evidence))
        calendar=dict(identity=11,start=start,end=end,sessions=[[start,start+hours*60]])
        put('profile.json',canonical(profile));put('calendar.json',canonical(calendar))
        raw=lzma.compress(b''.join(struct.pack('>IIIff',i*60000,100002,100000,1.,1.)
                                   for i in range(60)))
        put('raw.bi5',raw)
        entries=[]
        for i in range(hours):
            stamp=dt.datetime.fromtimestamp((start+i*60)*60,dt.timezone.utc)
            day=stamp.date().isoformat()
            p=dict(start=day,end=day,kind='tick',interval='M1',hour=stamp.hour,week=1)
            request=plan('dukascopy','EURUSD',**p)
            r=dict(provider='dukascopy',symbol='EURUSD',lineage='dukascopy',
                   bytes=len(raw),sha256=sha(raw),retrieved_ns=i+1,
                   request='local-import:raw.bi5' if i==0 else request,
                   execution_qualified=False,parameters=p)
            entry=dict(receipt=put(f'receipt-{i}.json',canonical(r)),
                       raw='raw.bi5',receipt_sha256=sha(canonical(r)))
            if i==0:
                v=dict(schema='TBIMPORTREVIEW01',receipt_sha256=sha(canonical(r)),
                       raw_sha256=sha(raw),provider='dukascopy',symbol='EURUSD',
                       original_request=request,evidence_sha256=sha(evidence),terms_reviewed=True)
                entry.update(review=put('review.json',canonical(v)),evidence='evidence')
            entries.append(entry)
        config=dict(provider='dukascopy',symbol='EURUSD',profile='profile.json',
                    profile_sha256=sha(canonical(profile)),profile_evidence='evidence',
                    calendar='calendar.json',calendar_sha256=sha(canonical(calendar)),
                    calendar_evidence='evidence',calendar_evidence_sha256=sha(evidence),
                    start=start,end=end,max_gap_ms=60000,basis='midpoint',archives=entries)
        put('plan.json',canonical(config))
        return root/'plan.json'

    def test_101_publishes_diagnostic_only(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=self.make(root);out=root/'output'
            r=run(p,out)
            self.assertEqual(r['status'],'DIAGNOSTIC_STREAM_PASS_PROVENANCE_HOLD')
            self.assertEqual(r['h1']['paired_h1'],101)
            self.assertEqual(len(r['corpus']['import_reviews']),1)
            self.assertFalse(r['execution_qualified'])
            self.assertFalse(r['training_qualified'])
            with (out/'quotes.tbq').open('rb') as f:self.assertEqual(sum(1 for _ in records(f)),6060)
            self.assertEqual(json.loads((out/'report.json').read_text())['status'],r['status'])
            with self.assertRaises(ValueError):run(p,out)

    def test_100_no_stream(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=self.make(root,100);out=root/'output'
            r=run(p,out)
            self.assertEqual(r['h1']['paired_h1'],100)
            self.assertIn('H1_COUNT_HOLD',r['blockers'])
            self.assertFalse((out/'quotes.tbq').exists())

    def test_missing_import_review(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=self.make(root);out=root/'output'
            v=json.loads(p.read_text())
            del v['archives'][0]['review'];del v['archives'][0]['evidence']
            p.write_bytes(canonical(v))
            with self.assertRaises(ValueError):run(p,out)
            self.assertFalse(out.exists())

    def test_wrong_review_origin(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=self.make(root);out=root/'output'
            review=root/'review.json';v=json.loads(review.read_text())
            v['original_request']+='/wrong'
            review.write_bytes(canonical(v))
            with self.assertRaises(ValueError):run(p,out)
            self.assertFalse(out.exists())


if __name__=='__main__':unittest.main()

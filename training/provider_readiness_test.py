import json
from pathlib import Path
import tempfile
import unittest
from archive_receipt_review import canonical,sha
from provider_archive_inventory_test import planner,t
from provider_readiness import run


class Test(unittest.TestCase):
    def test_empty_roster_accounted(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);c=p/'config';c.write_bytes(canonical(dict(cases=[])))
            r=run(c,p,p/'out',planner=planner,registry={},builder=lambda *a:self.fail('builder invoked'))
            self.assertEqual(len(r['rows']),10);self.assertEqual(r['status'],'TRAINING_HOLD')
            self.assertTrue(all(x['status']=='NOT_CONFIGURED' for x in r['rows']))
            self.assertFalse(r['training_qualified'])

    def test_missing_archives_no_builder(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);s=t(2024,1,1);e=s+120*1440
            evidence=b'fixture';(p/'evidence').write_bytes(evidence)
            profile=dict(provider='dukascopy',symbol='EURUSD',evidence_sha256=sha(evidence),divisor=100000)
            cal=dict(identity=1,start=s,end=e,sessions=[[s,s+60]])
            for n,v in [('profile',profile),('calendar',cal)]: (p/n).write_bytes(canonical(v))
            case=dict(provider='dukascopy',symbol='EURUSD',profile='profile',profile_sha256=sha(canonical(profile)),
                      profile_evidence='evidence',calendar='calendar',calendar_sha256=sha(canonical(cal)),
                      calendar_evidence='evidence',calendar_evidence_sha256=sha(evidence),start=s,end=e,max_gap_ms=60000,basis='midpoint')
            c=p/'config';c.write_bytes(canonical(dict(cases=[case])))
            r=run(c,p,p/'out',planner=planner,registry={'dukascopy':{'lineage':'dukascopy'}},builder=lambda *a:self.fail('builder invoked'))
            self.assertEqual(r['rows'][0]['status'],'INVENTORY_HOLD');self.assertEqual(r['rows'][0]['counts']['MISSING'],1)
            self.assertEqual(json.loads((p/'out'/'readiness.json').read_bytes()),r)
            self.assertFalse(r['training_qualified'])


if __name__=='__main__':unittest.main()

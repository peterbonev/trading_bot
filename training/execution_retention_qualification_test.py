import errno
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from execution_cost_attribution import pin, review
from retained_artifact_roster import Authority, Store, ZERO, canonical, digest


def fixture():
    a = dict(schema='TBMULTIFILLATTRIBUTION01', position_id=7, status='CLOSED',
             opened_ms=100, last_fill_ms=200, remaining_quantity='0', realized_gross='3/2',
             fills=[dict(event_sequence=1,native_fill='a',quantity='1/2',realized_gross='0'),
                    dict(event_sequence=2,native_fill='b',quantity='1/2',realized_gross='3/2')])
    c = dict(schema='TBEXECUTIONCOSTREVIEW01', attribution_sha256=pin(a), currency='USD',
             contract_multiplier='100',contract_kind='LINEAR_QUOTE',coverage='ALL_COSTS_THROUGH_LAST_FILL',
             fills=[dict(event_sequence=1,native_fill='a',full_fill_quantity='1',commission='2',currency='USD'),
                    dict(event_sequence=2,native_fill='b',full_fill_quantity='0.5',commission='-0.25',currency='USD')],
             funding=[dict(native_id='f',position_id=7,executed_ms=150,amount='0.5',currency='USD')])
    return a,c


class Costs(unittest.TestCase):
    def test_exact_costs(self):
        a,c=fixture(); r=review(a,c,pin(c))
        self.assertEqual((r['realized_gross'],r['allocated_commission'],r['funding_debit'],r['completed_net']),('150','3/4','1/2','595/4'))
        self.assertFalse(r['net_qualified'])
    def test_partial(self):
        a,c=fixture(); a.update(status='PARTIAL',remaining_quantity='1/2'); c['attribution_sha256']=pin(a)
        self.assertIsNone(review(a,c,pin(c))['completed_net'])
    def test_reject_coverage_and_identity(self):
        for mutate in [lambda c:c['fills'].pop(),lambda c:c['fills'][0].update(native_fill='z'),
                       lambda c:c['fills'][0].update(full_fill_quantity='0.1'),lambda c:c.update(contract_multiplier='0'),
                       lambda c:c.update(contract_kind='INVERSE'),lambda c:c['funding'].append(c['funding'][0]),
                       lambda c:c['funding'][0].update(executed_ms=201),lambda c:c['fills'][1].update(currency='EUR')]:
            a,c=fixture(); mutate(c)
            with self.assertRaises(ValueError): review(a,c,pin(c))
    def test_untrusted_or_changed_attribution(self):
        a,c=fixture()
        with self.assertRaises(ValueError): review(a,c,ZERO)
        a['realized_gross']='9'
        with self.assertRaises(ValueError): review(a,c,pin(c))


class Retention(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.e=Path(self.tmp.name)/'e'; self.e.mkdir(); self.p=Path(self.tmp.name)/'p'; self.p.mkdir()
        self.scope=digest(b'scope'); self.data={'receipt':b'\x00\xff','review':b'{}'}
        self.roster=dict(schema='TBARTIFACTROSTER01',members=[dict(name=k,size=len(v),sha256=digest(v)) for k,v in self.data.items()]);self.r=digest(canonical(self.roster))
    def test_binary_roster_retry_and_corruption(self):
        with Store(self.e) as s:
            self.assertEqual(s.retain(self.roster,self.r,self.data),self.data)
            self.assertEqual(s.retain(self.roster,self.r,self.data),self.data)
            (self.e/(digest(self.data['receipt'])+'.bin')).write_bytes(b'xx')
            with self.assertRaises(ValueError): s.load(self.r)
            with self.assertRaises(ValueError): s.retain(self.roster,self.r,self.data)
    def test_incomplete_or_symlink(self):
        with Store(self.e) as s:
            with self.assertRaises(ValueError): s.retain(self.roster,self.r,{'receipt':b'\x00\xff'})
            (self.e/(digest(self.data['receipt'])+'.bin')).symlink_to('/dev/null')
            with self.assertRaises(OSError): s.retain(self.roster,self.r,self.data)
            self.assertFalse((self.e/(self.r+'.roster')).exists())
    def test_sync_fault_retry(self):
        for fail in range(1,7):
            with tempfile.TemporaryDirectory() as d, Store(d) as s:
                real=os.fsync; n=0
                def sync(fd):
                    nonlocal n
                    n+=1
                    if n==fail: raise OSError(errno.EIO,'injected')
                    return real(fd)
                with patch('retained_artifact_roster.os.fsync',side_effect=sync):
                    with self.assertRaises(OSError): s.retain(self.roster,self.r,self.data)
                self.assertEqual(s.retain(self.roster,self.r,self.data),self.data)
    def test_generation_stale_and_rollback(self):
        with Store(self.e) as e, Authority(self.p) as a:
            e.retain(self.roster,self.r,self.data); first=a.advance(self.scope,(0,ZERO),self.r,e)
            second=a.advance(self.scope,first,self.r,e)
            self.assertEqual(a.current(self.scope,first),second)
            self.assertEqual(a.resolve(self.scope,first,e),(second,self.r,self.data))
            with self.assertRaises(ValueError): a.advance(self.scope,first,self.r,e)
            (self.p/(self.scope+'.00000000000000000002.pin')).unlink()
            with self.assertRaises(ValueError): a.current(self.scope,second)
    def test_missing_roster_and_same_store(self):
        with Store(self.e) as e, Authority(self.p) as a:
            with self.assertRaises(FileNotFoundError): a.advance(self.scope,(0,ZERO),self.r,e)
            with self.assertRaises(ValueError): a.advance(self.scope,(0,ZERO),self.r,a)
    def test_latest_missing_refuses_no_fallback(self):
        with Store(self.e) as e, Authority(self.p) as a:
            e.retain(self.roster,self.r,self.data); first=a.advance(self.scope,(0,ZERO),self.r,e)
            data={'latest':b'new'}; roster=dict(schema='TBARTIFACTROSTER01',members=[dict(name='latest',size=3,sha256=digest(b'new'))]); r=digest(canonical(roster))
            e.retain(roster,r,data); a.advance(self.scope,first,r,e)
            (self.e/(digest(b'new')+'.bin')).unlink()
            with self.assertRaises(FileNotFoundError): a.resolve(self.scope,first,e)
    def test_independent_process_death_lock_release(self):
        with Store(self.e) as e, Authority(self.p) as a:
            e.retain(self.roster,self.r,self.data); first=a.advance(self.scope,(0,ZERO),self.r,e)
        code="from retained_artifact_roster import Authority; import sys,time; a=Authority(sys.argv[1]); lock=a._lock(); print('locked',flush=True); time.sleep(60)"
        p=subprocess.Popen([sys.executable,'-c',code,str(self.p)],stdout=subprocess.PIPE,text=True,cwd=Path(__file__).parent)
        try: self.assertEqual(p.stdout.readline().strip(),'locked'); p.kill(); self.assertEqual(p.wait(timeout=5),-9)
        finally:
            if p.poll() is None: p.kill(); p.wait()
            p.stdout.close()
        code="from retained_artifact_roster import Authority,Store; import sys; a=Authority(sys.argv[1]); e=Store(sys.argv[2]); print(a.advance(sys.argv[3],(1,sys.argv[4]),sys.argv[5],e)[0])"
        result=subprocess.run([sys.executable,'-c',code,str(self.p),str(self.e),self.scope,first[1],self.r],capture_output=True,text=True,timeout=5,cwd=Path(__file__).parent,check=True)
        self.assertEqual(result.stdout.strip(),'2')


if __name__=='__main__': unittest.main()

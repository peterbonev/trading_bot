"""Independent process crash tests for the generic retention authority."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from retained_artifact_roster import Authority, Store, ZERO, canonical, digest
from execution_cost_provenance import bind
from execution_cost_attribution import pin
from execution_retention_qualification_test import fixture


class Provenance(unittest.TestCase):
    def setup_case(self):
        a,c=fixture()
        m=dict(scope_sha256='1'*64,heads=['2'*64,'3'*64],rows=[
            dict(event=dict(kind='FILL',seq=i,quantity=qty),source=dict(native_fill=f))
            for i,qty,f in [(1,'1','a'),(2,'0.5','b')]])
        a.update(symbol='EURUSD',mapping_sha256=pin(m),execution_heads=m['heads'])
        c['attribution_sha256']=pin(a)
        k=dict(schema='TBLINEARCONTRACTREVIEW01',scope_sha256=m['scope_sha256'],symbol='EURUSD',
               quote_currency='USD',quantity_unit='CONTRACTS',multiplier='100',kind='LINEAR_QUOTE')
        return a,m,c,k
    def test_exact_mapping(self):
        a,m,c,k=self.setup_case(); r=bind(a,m,c,pin(c),k,pin(k))
        self.assertTrue(r['journal_quantity_bound']);self.assertEqual(r['completed_net'],'595/4')
        self.assertFalse(r['net_qualified'])
    def test_reject_cost_quantity_contract_and_mapping(self):
        for change in (lambda a,m,c,k:c['fills'][0].update(full_fill_quantity='2'),
                       lambda a,m,c,k:k.update(multiplier='99'),lambda a,m,c,k:k.update(quantity_unit='LOTS'),
                       lambda a,m,c,k:k.update(quote_currency='EUR'),lambda a,m,c,k:m.update(heads=['4'*64,'5'*64]),
                       lambda a,m,c,k:m['rows'].append(m['rows'][0])):
            a,m,c,k=self.setup_case();change(a,m,c,k)
            with self.assertRaises(ValueError):bind(a,m,c,pin(c),k,pin(k))


WORKER = '''
import os,sys
from retained_artifact_roster import Authority,Store
root,evidence,scope,first,roster,ordinal,phase=sys.argv[1:]
real=os.fsync;n=0
def crash(fd):
    global n
    n+=1
    if n==int(ordinal) and phase=='before': os._exit(23)
    real(fd)
    if n==int(ordinal) and phase=='after': os._exit(23)
os.fsync=crash
with Authority(root) as a, Store(evidence) as e:
    a.advance(scope,(1,first),roster,e)
'''
RECOVER = '''
import sys
from retained_artifact_roster import Authority,Store
root,evidence,scope,first,roster=sys.argv[1:]
with Authority(root) as a, Store(evidence) as e:
    floor=(1,first); current=a.current(scope,floor)
    if current==floor: current=a.advance(scope,floor,roster,e)
    anchor,pin,data=a.resolve(scope,current,e)
    assert anchor==current and pin==roster and data=={'receipt':b'new'}
    print(anchor[0])
'''


class Restart(unittest.TestCase):
    def test_independent_publication_death_matrix(self):
        # advance syncs roster and artifact, evidence directory, authority temp,
        # authority directory: five fsync boundaries for a one-member roster.
        for ordinal in range(1,6):
            for phase in ('before','after'):
                with self.subTest(ordinal=ordinal,phase=phase), tempfile.TemporaryDirectory() as td:
                    p=Path(td)/'p';e=Path(td)/'e';p.mkdir();e.mkdir();scope=digest(b'scope')
                    def retain(s,raw):
                        roster=dict(schema='TBARTIFACTROSTER01',members=[dict(name='receipt',size=len(raw),sha256=digest(raw))])
                        rp=digest(canonical(roster));s.retain(roster,rp,{'receipt':raw});return rp
                    with Store(e) as s, Authority(p) as a:
                        old=retain(s,b'old');new=retain(s,b'new');first=a.advance(scope,(0,ZERO),old,s)
                    args=[str(p),str(e),scope,first[1],new]
                    death=subprocess.run([sys.executable,'-B','-c',WORKER,*args,str(ordinal),phase],cwd=Path(__file__).parent,timeout=10)
                    self.assertEqual(death.returncode,23)
                    fresh=subprocess.run([sys.executable,'-B','-c',RECOVER,*args],cwd=Path(__file__).parent,capture_output=True,text=True,timeout=10,check=True)
                    self.assertEqual(fresh.stdout.strip(),'2')


if __name__=='__main__':unittest.main()

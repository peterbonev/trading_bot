import unittest
from dataclasses import replace
from calendar_decision_features import load_bank, build, Market, canonical, digest
from calendar_decision_fold import assemble
from test_calendar_decision_features import artifact, packet, NOW, T

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw,m,scope=artifact();bank=load_bank(raw,m,scope=scope,manifest_sha256=digest(m))
        cls.f=build(bank,packet(),Market('XAUUSD',NOW,NOW-50,2499.9,2500.1,.01,.2,1.,1.,500,.1),
                    scope=scope,session_end_ms=NOW+3600000)
    def manifest(self):
        return dict(schema='TBCALENDARDECISIONLABELS01',status='SYNTHETIC_FIXTURE',kind='entry',
                    scope=self.f.scope,expert_sha256=self.f.expert_sha256,cost_sha256='b'*64,window=[30000,51000],
                    rows=[dict(feature_sha256=self.f.identity,receipt_sha256='c'*64,label_end_ms=NOW+300000,
                               action=1,horizon=0,stop=1.,target=2.)])
    def join(self,m=None,fs=None,**kw):
        raw=canonical(self.manifest() if m is None else m)
        return assemble([self.f] if fs is None else fs,raw,trusted_sha256=kw.pop('trusted_sha256',digest(raw)),
                        cost_sha256=kw.pop('cost_sha256','b'*64),expert_fit_end=20000,fixture=kw.pop('fixture',True),**kw)
    def test_exact_join(self):
        z=self.join();self.assertEqual(z.x.shape,(1,2840));self.assertEqual(z.action.tolist(),[1]);self.assertEqual(z.intervals.tolist(),[[36000,T,T+6]])
        self.assertFalse(z.x.flags.writeable)
    def test_wrong_identity(self):
        with self.assertRaises(ValueError):self.join(fs=[replace(self.f,symbol='EURUSD')])
    def test_wrong_pin_or_cost(self):
        with self.assertRaises(ValueError):self.join(trusted_sha256='0'*64)
        with self.assertRaises(ValueError):self.join(cost_sha256='0'*64)
    def test_window_crossing(self):
        m=self.manifest();m['rows'][0]['label_end_ms']=51000*60000
        with self.assertRaises(ValueError):self.join(m)
        m=self.manifest();m['window'][0]=37000
        with self.assertRaises(ValueError):self.join(m)
    def test_fixture_not_reviewed(self):
        with self.assertRaises(ValueError):self.join(fixture=False)
    def test_bad_labels(self):
        m=self.manifest();m['rows'][0]['action']=0
        with self.assertRaises(ValueError):self.join(m)
    def test_duplicate_origin(self):
        m=self.manifest();m['rows']*=2
        with self.assertRaises(ValueError):self.join(m,fs=[self.f,self.f])

if __name__=='__main__':unittest.main(verbosity=2)

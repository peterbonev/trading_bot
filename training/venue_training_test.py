import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from venue_training import Scope, ROLES, _campaign, campaign, load_bank, bind_replay, pin

class VenueTrainingTest(unittest.TestCase):
    def setUp(self):
        self.events=[]
        self.a=Scope('dukascopy','jforex','demo',1,1,'a'*64,'b'*64,'c'*64,
                     'd'*64,'e'*64,'f'*64,'0'*64,100,200)
        self.b=replace(self.a,venue='fxcm',feed='native',source_id=2,
                       corpus_set_sha256='1'*64,train_sha256='2'*64,
                       calibration_sha256='3'*64,cost_sha256='4'*64)
    def factory(self,s,seed):
        events=self.events
        events.append(('start',s.venue,seed))
        class Trainer:
            def step(self,cycle):
                events.append(('step',s.venue,cycle))
                return dict(scope_sha256=s.identity,cycle=cycle,
                    train_sha256=s.train_sha256,calibration_sha256=s.calibration_sha256,
                    objective_sha256=s.objective_sha256,cost_sha256=s.cost_sha256,
                    eligible=cycle!=3,calibration_score=(1,3,100)[cycle-1],
                    artifacts={r:f'{s.venue}/{seed}/{cycle}/{r}'.encode() for r in ROLES})
            def close(self):
                events.append(('close',s.venue))
        return Trainer()
    def test_public_campaign_fails_closed(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                campaign([self.a],root,self.factory,cycles=3,master_seed=7)
            self.assertFalse(self.events)
            self.assertFalse(list(Path(root).iterdir()))

    def test_isolated_order_and_selection(self):
        with tempfile.TemporaryDirectory() as root:
            a,b=_campaign([self.a,self.b],root,self.factory,cycles=3,master_seed=7)
            self.assertEqual([a['selected_cycle'],b['selected_cycle']],[2,2])
            self.assertNotEqual(a['seed'],b['seed'])
            self.assertEqual(self.events[4],('close','dukascopy'))
            self.assertEqual(self.events[5][:2],('start','fxcm'))
            self.assertFalse(a['test_qualified'])
            self.assertFalse(b['production_qualified'])
            self.assertNotEqual(load_bank(root,self.a)[1]['experts'],
                                load_bank(root,self.b)[1]['experts'])
            with self.assertRaises(ValueError):
                _campaign([self.a],root,self.factory,cycles=3,master_seed=7)
    def test_wrong_scope_and_tamper(self):
        with tempfile.TemporaryDirectory() as root:
            a,=_campaign([self.a],root,self.factory,cycles=2,master_seed=7)
            with self.assertRaises(ValueError):
                load_bank(root,replace(self.a,cost_sha256='9'*64))
            path=Path(root).joinpath(*self.a.key,'1','experts.bin')
            path.write_bytes(b'wrong')
            with self.assertRaises(ValueError):load_bank(root,self.a)
    def test_replay_scope(self):
        with tempfile.TemporaryDirectory() as root:
            a,=_campaign([self.a],root,self.factory,cycles=2,master_seed=7)
            m=dict(source_id=1,partition_sha256=self.a.partition_sha256)
            c=dict(venue=self.a.venue,feed=self.a.feed,execution_profile=self.a.execution_profile,
                   cost_sha256=self.a.cost_sha256,model_bank_sha256=pin(a))
            self.assertTrue(bind_replay(a,self.a,m,c))
            with self.assertRaises(ValueError):bind_replay(a,self.a,dict(m,source_id=2),c)
            with self.assertRaises(ValueError):bind_replay(a,self.a,m,dict(c,venue='fxcm'))
    def test_no_eligible_checkpoint_stops_campaign(self):
        def factory(s,seed):
            t=self.factory(s,seed)
            step=t.step
            t.step=lambda i:dict(step(i),eligible=False)
            return t
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                _campaign([self.a,self.b],root,factory,cycles=2,master_seed=7)
            self.assertEqual(self.events[-1],('close','dukascopy'))
            self.assertFalse(list(Path(root).iterdir()))
    def test_duplicate_training_corpus(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                _campaign([self.a,replace(self.b,train_sha256=self.a.train_sha256)],
                         root,self.factory,cycles=2,master_seed=7)
            self.assertFalse(self.events)

if __name__=='__main__':unittest.main()

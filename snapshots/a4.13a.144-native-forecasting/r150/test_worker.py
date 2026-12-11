import time,unittest,os
from r150.worker import Worker,monotonic_ms
from r150.scheduler import Scheduler,M
from r149.service import Consumer
from protection import Position
def wait(w,condition,seconds=15):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        w.drain()
        if condition():return
        time.sleep(.01)
    raise AssertionError('worker timeout')
class Tests(unittest.TestCase):
    def make(self,mode='fixture',deadline=5000,path=None):
        w=Worker(mode,path,deadline);self.addCleanup(w.close);wait(w,lambda:w.ready or w.held);self.assertTrue(w.ready);w.reset(1);return w
    def submit(self,w,origin=5*M):return w.submit(1,'EUR/USD',5,origin,origin,(1.1,)*256)
    def test_completion(self):
        w=self.make();self.assertTrue(self.submit(w));wait(w,lambda:w.pending is None);self.assertEqual(len(w.completed),1)
    def test_generation(self):
        w=self.make('slow');self.assertTrue(self.submit(w));w.reset(2);wait(w,lambda:w.pending is None);self.assertFalse(w.completed)
    def test_timeout(self):
        w=self.make('slow',100);self.assertTrue(self.submit(w));self.assertFalse(self.submit(w,10*M));wait(w,lambda:w.held);self.assertFalse(w.completed)
    def test_failure(self):
        w=self.make('fail');self.assertTrue(self.submit(w));wait(w,lambda:w.pending is None);self.assertEqual(w.failed,1);self.assertFalse(w.completed)
    def test_protection_while_busy(self):
        w=self.make('slow');sc=Scheduler(w);c=Consumer(sc)
        c.push(b'BEGIN F 1\n');c.push(b'BEGIN T 2\n')
        c.push(b'U2 2 3 USD 10000000000 9500000000 100 1000\n')
        c.push(b'U3 2 4 EUR/USD -100000000000 110000000 1001\n')
        c.push(b'W 1 4 EUR/USD 20261130-12:00:00.000 110000000 110002000 1002\n')
        q=c.quotes[-1];c.o.register_fixture(Position(q.epoch,q.symbol,-100000000000,q.at,q.at+120000,110100000,109800000,109900000,110050000,'SHORT_B',2))
        self.assertTrue(self.submit(w));start=time.monotonic()
        c.push(b'W 1 5 EUR/USD 20261130-12:00:01.000 110100000 110102000 1003\n')
        self.assertLess(time.monotonic()-start,.5);self.assertEqual(c.alerts[-1]['reason'],'STOP_BREACHED');self.assertIsNotNone(w.pending)
        c.push(b'END F 1 TRANSPORT_LOST\n');self.assertIsNone(w.epoch);self.assertFalse(w.completed)
    def test_real_model(self):
        path=os.environ.get('R150_MODEL')
        if not path:self.skipTest('local pinned model unavailable')
        w=self.make('model',15000,path)
        for n in (1,5):
            t=n*256*M;x=tuple(1.09+i*.00001 for i in range(256))
            self.assertTrue(w.submit(1,'EUR/USD',n,t,t,x));wait(w,lambda:w.pending is None)
            v=w.completed[(1,'EUR/USD',n,t)];self.assertEqual(len(v[0]),7)
            print('ACTUAL_CPU_INFERENCE',n,'queue_ms',v[4],'inference_ms',v[5],flush=True)
if __name__=='__main__':unittest.main(verbosity=2)

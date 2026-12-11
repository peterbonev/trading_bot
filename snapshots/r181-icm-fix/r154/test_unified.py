import datetime as dt,os,tempfile,unittest
from r154.unified import Unified
from r150.worker import Worker,monotonic_ms,M
from r150.test_worker import wait
from r152.audit import Ledger
from protection import Position

class Tests(unittest.TestCase):
    def make(self,mode='fixture',path=None):
        w=Worker(mode,path,15000);self.addCleanup(w.close)
        wait(w,lambda:w.ready or w.held);self.assertTrue(w.ready)
        return w,Unified(w,{'EUR/USD':1000},5.,clock=monotonic_ms)
    def begin(self,c):
        t=monotonic_ms()
        for x in ('BEGIN F 1','BEGIN T 2',f'U2 2 3 USD 10000000000 9500000000 100 {t}',f'U3 2 4 EUR/USD -100000000000 110000000 {t}',f'AI 1 3 EUR/USD 1 {t}'):c.push((x+'\n').encode())
    def quote(self,c,i,minute,bid=110000000):
        t=dt.datetime(2026,11,30,12,tzinfo=dt.timezone.utc)+dt.timedelta(minutes=minute)
        c.push(f'W 1 {i} EUR/USD {t:%Y%m%d-%H:%M:%S}.000 {bid} {bid+2000} {monotonic_ms()}\n'.encode())
    def test_same_epoch_reset(self):
        w,c=self.make('slow');w.reset(1)
        self.assertTrue(w.submit(1,'EUR/USD',5,5*M,5*M,(1.1,)*256))
        w.reset(None);w.reset(1);wait(w,lambda:w.pending is None)
        self.assertFalse(w.completed)
    def test_restriction_fence(self):
        w,c=self.make('slow');self.begin(c);self.quote(c,4,0)
        self.assertTrue(w.submit(1,'EUR/USD',5,5*M,5*M,(1.1,)*256))
        c.push(f'AI 1 5 EUR/USD 2 {monotonic_ms()}\n'.encode())
        c.push(f'AI 1 6 EUR/USD 1 {monotonic_ms()}\n'.encode())
        self.quote(c,7,1);wait(w,lambda:w.pending is None)
        self.assertFalse(w.completed);self.assertEqual(c.restriction_resets,2)
        self.assertFalse(c.forecast_scheduler.history)
        self.assertEqual(c.exposures['EUR/USD'],-100000000000)
    def test_protection(self):
        w,c=self.make('slow');self.begin(c);self.quote(c,4,0)
        q=c.quotes[-1];c.o.register_fixture(Position(q.epoch,q.symbol,-100000000000,q.at,q.at+120000,110100000,109800000,109900000,110050000,'SHORT_B',2))
        self.assertTrue(w.submit(1,'EUR/USD',5,5*M,5*M,(1.1,)*256))
        self.quote(c,5,1,110100000)
        self.assertEqual(c.alerts[-1]['reason'],'STOP_BREACHED');self.assertIsNotNone(w.pending)
        c.push(b'END F 1 TRANSPORT_LOST\n')
        self.assertIsNone(w.epoch);self.assertFalse(c.admission.structures);self.assertFalse(c.status);self.assertFalse(c.books)
    def test_actual_stream_forecast(self):
        path=os.environ.get('R154_MODEL')
        if not path:self.skipTest('model absent')
        w,c=self.make('model',path);self.begin(c)
        # Actual candle-driven warmup; synthetic quote timestamps and prices.
        for i in range(129):self.quote(c,i+4,i,110000000+i*100)
        wait(w,lambda:w.pending is None)
        self.assertTrue(any(k[2]==1 for k in w.completed))
        for i in range(129,641):self.quote(c,i+4,i,110000000+i*100)
        wait(w,lambda:w.pending is None)
        # The single slot may drop the first M5 boundary; pace subsequent boundary.
        for i in range(641,646):
            self.quote(c,i+4,i,110000000+i*100)
            wait(w,lambda:w.pending is None)
        self.assertTrue(any(k[2]==5 for k in w.completed))
        self.assertFalse(c.forecast_failures);self.assertFalse(c.admission_failures)
        print('ACTUAL_CANDLE_DRIVEN_CPU_FORECAST_PASS',flush=True)
    def test_review_archive(self):
        w,c=self.make();self.begin(c)
        # Explicit injected diagnostic candidate, not a naturally nominated trade.
        class Hook:
            def reset(self):pass
            def push(self,q,rows,candidates,receipt):
                return [dict(epoch=q.epoch,symbol=q.symbol,sequence=q.sequence,signal_ms=q.at,quote_ms=q.at,bid=q.bid,ask=q.ask,receipt_ms=receipt,decision_ms=receipt,reason='FORECAST_UNAVAILABLE',plan=None,execution_enabled=False)]
        c.admission=Hook();self.quote(c,4,0)
        self.assertEqual(len(c.reviews),1);self.assertEqual(c.reviews[0][2]['risk_admission'],'HOLD')
        self.assertEqual(c.reviews[0][0]['books']['EUR/USD']['sequence'],4)
        c.push(b'END F 1 CONTROLLED\n');c.push(b'END T 2 CONTROLLED\n');self.assertTrue(c.eof())
        with tempfile.TemporaryDirectory() as t:
            l=Ledger(t)
            try:
                [(k,new)]=c.archive(l);self.assertTrue(new)
                self.assertEqual(l.read(k)['review']['risk_admission'],'HOLD')
            finally:l.close()
if __name__=='__main__':unittest.main(verbosity=2)

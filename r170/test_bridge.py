import unittest
from types import SimpleNamespace
from r169.test_tiers import path
from r170.bridge import BatchBridge

class Tests(unittest.TestCase):
    def test_batch_path(self):
        b=BatchBridge('EUR/USD')
        for seq,r in enumerate(path(),1):b([r],SimpleNamespace(symbol='EUR/USD',sequence=seq,at=r['observed_at_ms']),True)
        self.assertEqual(b.result()['counts'],dict(batches=8,NONE=5,EARLY_VIRTUAL=1,ADVANCE=2));self.assertFalse(b.result()['execution_enabled'])
    def test_unknown_market_resets(self):
        b=BatchBridge('EUR/USD')
        for seq,r in enumerate(path(),1):b([r],SimpleNamespace(symbol='EUR/USD',sequence=seq,at=r['observed_at_ms']),seq!=7)
        self.assertEqual(b.result()['counts']['unknown_market_batches'],1);self.assertNotIn('ADVANCE',b.result()['counts']);self.assertEqual(b.observer.episode.tier,0)
    def test_identity_and_clock(self):
        b=BatchBridge('EUR/USD');r=path()[0]
        for q in (SimpleNamespace(symbol='GBP/USD',sequence=1,at=r['observed_at_ms']),SimpleNamespace(symbol='EUR/USD',sequence=1,at=r['observed_at_ms']+1)):
            with self.assertRaisesRegex(ValueError,'BATCH_BINDING'):b([r],q,True)

if __name__=='__main__':unittest.main(verbosity=2)

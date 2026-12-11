"""Reuse R153 encrypted peer fixtures with unified observer, real model worker."""
import os
from r153 import test_tls as suite
from r154.service import run
def run_unified(binary,config):
    p,c,clean=run(binary,config,model=os.environ['R154_MODEL'])
    if c.worker.completed or c.forecast_scheduler.history or c.admission.structures or c.status or c.books:
        raise RuntimeError('unified stale state')
    if c.worker.process.is_alive():raise RuntimeError('worker leak')
    if c.forecast_failures or c.admission_failures or c.review_failures:raise RuntimeError('integration errors')
    print('UNIFIED_FIXTURE_TEARDOWN_PASS')
    return p,c,clean
if __name__=='__main__':
    suite.run=run_unified
    suite.main()

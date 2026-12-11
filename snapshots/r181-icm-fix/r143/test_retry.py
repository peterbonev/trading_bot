from types import SimpleNamespace
import unittest
from retry import retry_allowed,run_recovery
GOOD='FIX_READ_ONLY HOLD\nUNRESOLVED 0\nRECONCILIATION_COMPLETE false\nEXECUTION_ENABLED false\nFIX_RETRY_ELIGIBLE 1\nFIX_LOCAL_LOGOUT_STALE_PASS\n'
def result(code=75,text=GOOD):return (SimpleNamespace(returncode=code,stdout=text),)
class Tests(unittest.TestCase):
    def test_allowed(self):self.assertTrue(retry_allowed(75,GOOD,1,3))
    def test_ambiguous(self):
        for x in ('FIX_RETRY_ELIGIBLE 0','UNRESOLVED 1','FIX_READ_ONLY OBSERVED','EXECUTION_ENABLED true','FIX_LOCAL_LOGOUT_STALE_PASS'):
            self.assertFalse(retry_allowed(75,GOOD+x+'\n',1,3))
    def test_missing(self):
        for line in GOOD.splitlines():self.assertFalse(retry_allowed(75,GOOD.replace(line+'\n',''),1,3))
    def test_wrong_exit(self):
        for code in (0,2,-9,False,74):self.assertFalse(retry_allowed(code,GOOD,1,3))
    def test_limits(self):
        for n,m in ((0,3),(3,3),(1,4),(1,1),(True,3)):self.assertFalse(retry_allowed(75,GOOD,n,m))
    def test_bounded(self):
        waits=[];r=run_recovery(lambda n:result(),3,waits.append)
        self.assertEqual(len(r),3);self.assertEqual(waits,[30,60])
    def test_terminal(self):
        waits=[];self.assertEqual(len(run_recovery(lambda n:result(2),3,waits.append)),1);self.assertEqual(waits,[])
    def test_success(self):
        waits=[];self.assertEqual(len(run_recovery(lambda n:result(75 if n==1 else 0),3,waits.append)),2);self.assertEqual(waits,[30])
if __name__=='__main__':unittest.main(verbosity=2)

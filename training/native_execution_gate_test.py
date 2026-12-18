import json, tempfile, unittest
from pathlib import Path
from native_execution_gate import TESTS, registered, report

class Gate(unittest.TestCase):
    def test_registration(self):
        registered(json.dumps({'tests':[{'name':t} for t in TESTS]}))
        for names in (TESTS[:-1],TESTS+(TESTS[0],)):
            with self.assertRaises(ValueError):registered(json.dumps({'tests':[{'name':t} for t in names]}))
    def test_reports(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'junit.xml'
            rows=[f'<testcase name="{t}" status="run" time="1.0"/>' for t in TESTS]
            def write(r):p.write_text('<testsuite>'+''.join(r)+'</testsuite>')
            write(rows);self.assertEqual(report(p),{t:1.0 for t in TESTS})
            for rows2 in (rows[:-1],rows+[rows[0]],rows[:-1]+[rows[-1].replace('status="run"','status="notrun"')],rows[:-1]+[rows[-1].replace('/>','><skipped/></testcase>')],rows[:-1]+[rows[-1].replace('/>','><failure/></testcase>')]):
                write(rows2)
                with self.assertRaises(ValueError):report(p)
if __name__=='__main__':unittest.main()

"""Launcher contract tests using a disposable local dev worktree and fake agent."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'development_loop.py'
spec = importlib.util.spec_from_file_location('devloop', SCRIPT)
loop = importlib.util.module_from_spec(spec)
spec.loader.exec_module(loop)


def run(cwd, *args):
    p = subprocess.run(args, cwd=cwd, text=True, capture_output=True)
    if p.returncode:
        raise AssertionError((p.args, p.stdout, p.stderr))
    return p.stdout


class DevelopmentLoopTest(unittest.TestCase):
    def setUp(self):
        self.ctx = tempfile.TemporaryDirectory()
        self.repo = Path(self.ctx.name)
        run(self.repo, 'git', 'init', '-q', '-b', 'dev')
        run(self.repo, 'git', 'config', 'user.email', 'agent-test@example.invalid')
        run(self.repo, 'git', 'config', 'user.name', 'Agent Test')
        for name in loop.REQUIRED:
            (self.repo / name).write_text(name, encoding='utf-8')
        (self.repo / '.gitignore').write_text('.agent-loop/\n')
        run(self.repo, 'git', 'add', '.gitignore', *loop.REQUIRED)
        run(self.repo, 'git', 'commit', '-qm', 'baseline')
        self.agent = self.repo / 'fake_agent.py'
        self.agent.write_text('''\
import json, pathlib, re, sys
p=sys.stdin.read()
path=re.search(r"write UTF-8 JSON to (\\S+) with",p).group(1)
cycle=int(re.search(r"Cycle (\\d+):",p).group(1))
pathlib.Path(path).write_text(json.dumps({"schema":1,"cycle":cycle,"status":"COMPONENT PASS","next_task":"M02.2","evidence":["test witness"]}))
''')
        (self.repo / 'fake_agent.py').write_text(self.agent.read_text())

    def tearDown(self):
        self.ctx.cleanup()

    def call(self, *args):
        return subprocess.run([sys.executable,str(SCRIPT),'--repo',str(self.repo),'--agent-cmd',f'{sys.executable} fake_agent.py',*args],capture_output=True,text=True)

    def test_refuse_main_branch(self):
        run(self.repo,'git','switch','-q','-c','main')
        r=self.call()
        self.assertEqual(r.returncode,1)
        self.assertIn('linked dev worktree required',r.stderr)

    def test_auto_stall_and_resume(self):
        r=self.call('--max-cycles','8','--max-stalls','2')
        self.assertEqual(r.returncode,2,r.stderr+r.stdout)
        state=json.loads((self.repo/'.agent-loop/checkpoint.json').read_text())
        self.assertEqual(state['cycle'],2)
        r=self.call('--max-cycles','1')
        self.assertEqual(r.returncode,0,r.stderr+r.stdout)
        state=json.loads((self.repo/'.agent-loop/checkpoint.json').read_text())
        self.assertEqual(state['cycle'],3)
        journal=(self.repo/'.agent-loop/journal.jsonl').read_text().splitlines()
        self.assertEqual(len(journal),3)
        self.assertEqual(run(self.repo,'git','status','--porcelain').strip(),'?? fake_agent.py')

    def test_invalid_checkpoint_refused(self):
        self.agent.write_text('print("I did not write the checkpoint")')
        r=self.call('--max-cycles','1')
        self.assertEqual(r.returncode,1)
        self.assertIn('mandatory checkpoint',r.stderr)

    def test_operator_review_does_not_activate(self):
        self.agent.write_text(self.agent.read_text().replace('"evidence":["test witness"]','"evidence":["test witness"],"ready_for_operator_review":True'))
        r=self.call('--max-cycles','5')
        self.assertEqual(r.returncode,0,r.stderr+r.stdout)
        self.assertIn('production disabled',r.stdout)
        self.assertNotIn('PRODUCTION_ACTIVE',r.stdout)


if __name__ == '__main__':
    unittest.main()

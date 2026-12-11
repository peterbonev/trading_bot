import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from account_lease import account_lease, LeaseBusy


class LeaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.directory = self.root / 'leases'
    def tearDown(self): self.tmp.cleanup()
    def lease(self, account='42'): return account_lease(account, self.directory)
    def test_exclusive_and_reusable(self):
        with self.lease():
            with self.assertRaises(LeaseBusy):
                with self.lease(): pass
        with self.lease(): pass
    def test_independent_accounts(self):
        with self.lease('42'), self.lease('43'): pass
    def test_unsafe_directory(self):
        self.directory.mkdir(mode=0o755)
        with self.assertRaises(PermissionError):
            with self.lease(): pass
    def test_symlink_directory(self):
        self.directory.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(OSError):
            with self.lease(): pass
    def test_symlink_lock(self):
        with self.lease(): pass
        lock = next(self.directory.glob('*.lock')); lock.unlink()
        target = self.root / 'target'; target.write_text('safe')
        lock.symlink_to(target)
        with self.assertRaises(OSError):
            with self.lease(): pass
        self.assertEqual(target.read_text(), 'safe')
    def test_insecure_file(self):
        with self.lease(): pass
        next(self.directory.glob('*.lock')).chmod(0o644)
        with self.assertRaises(PermissionError):
            with self.lease(): pass
    def test_reject_whitespace_alias(self):
        for account in ('', ' ', ' 42', '42 '):
            with self.assertRaises(ValueError):
                with self.lease(account): pass
    def test_real_other_process_denied(self):
        code = ('from account_lease import account_lease, LeaseBusy\n'
                'import sys\ntry:\n with account_lease("42",sys.argv[1]): pass\n'
                'except LeaseBusy: sys.exit(75)\n')
        with self.lease():
            r = subprocess.run([sys.executable, '-c', code, str(self.directory)],
                               cwd=Path(__file__).parent, timeout=5)
            self.assertEqual(r.returncode, 75)
    @unittest.skipUnless(shutil.which('java') and shutil.which('javac'), 'JDK required')
    def test_real_jvm_holds_inherited_lock_after_parent_close(self):
        source = self.root / 'LeaseChild.java'
        source.write_text('public class LeaseChild { public static void main(String[] a) throws Exception { '
                          'System.out.println("READY"); System.out.flush(); System.in.read(); } }')
        subprocess.run(['javac', '-d', str(self.root), str(source)], check=True, timeout=20)
        child = None
        try:
            with self.lease() as fd:
                child = subprocess.Popen(['java', '-cp', str(self.root), 'LeaseChild'], pass_fds=(fd,),
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                import select
                self.assertTrue(select.select([child.stdout], [], [], 5)[0])
                self.assertEqual(child.stdout.readline(), b'READY\n')
            with self.assertRaises(LeaseBusy):
                with self.lease(): pass
        finally:
            if child is not None:
                child.communicate(input=b'x', timeout=5)
        self.assertEqual(child.returncode, 0)
        with self.lease(): pass


if __name__ == '__main__': unittest.main()

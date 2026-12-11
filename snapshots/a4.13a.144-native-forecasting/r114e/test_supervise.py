import io
import os
import tempfile
from pathlib import Path
from contextlib import redirect_stdout
import struct
import sys
import subprocess
from unittest.mock import patch, Mock
import unittest
from supervise import credentials_frame, supervise, run_child, stop_signal, environment_credentials, CREDENTIAL_KEYS, qualification_result


class Tests(unittest.TestCase):
    def test_environment_credentials_consumed(self):
        with patch.dict(os.environ, dict(zip(CREDENTIAL_KEYS, ('u', 'p', 'i'))), clear=True):
            self.assertEqual(environment_credentials(), ('u', 'p', 'i'))
            self.assertTrue(all(k not in os.environ for k in CREDENTIAL_KEYS))
    def test_missing_environment_credentials(self):
        with patch.dict(os.environ, {CREDENTIAL_KEYS[0]:'u'}, clear=True):
            with self.assertRaises(ValueError): environment_credentials()
            self.assertNotIn(CREDENTIAL_KEYS[0], os.environ)
    def test_quiet_child(self):
        child = Mock(returncode=0)
        with patch('supervise.subprocess.Popen', return_value=child) as popen:
            self.assertEqual(run_child([], b'', None, {}, quiet=True), 0)
            self.assertEqual(popen.call_args.kwargs['stdout'], subprocess.DEVNULL)
            self.assertEqual(popen.call_args.kwargs['stderr'], subprocess.DEVNULL)
    def test_qualification_requires_marker_and_success_exit(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'qualification.status'
            self.assertEqual(qualification_result(d, 0), 2)
            p.write_text('AUTHENTICATED_DEMO_PASS\n')
            self.assertEqual(qualification_result(d, 0), 0)
            self.assertEqual(qualification_result(d, 75), 2)
            p.write_text('AUTH_QUALIFICATION_HOLD\n')
            self.assertEqual(qualification_result(d, 0), 2)
    def test_qualification_timeout_reaps_child(self):
        child = Mock(returncode=None)
        child.communicate.side_effect = subprocess.TimeoutExpired('fixture', 150)
        child.wait.return_value = -15
        with patch('supervise.subprocess.Popen', return_value=child):
            with self.assertRaises(subprocess.TimeoutExpired):
                run_child([], b'', None, {}, timeout=150)
        child.terminate.assert_called_once()
        child.wait.assert_called_once()
    def test_frame(self):
        f = credentials_frame('ü', 'abc', '42'); b = io.BytesIO(f)
        self.assertEqual([b.read(struct.unpack('>I', b.read(4))[0]) for _ in range(3)],
                         [b'\xc3\xbc', b'abc', b'42'])
        self.assertEqual(b.read(), b'')
    def test_invalid_frame(self):
        for fields in [('', 'p', 'i'), ('u', 'x'*4097, 'i'), ('u', 'p', 'x\x00')]:
            with self.assertRaises(ValueError): credentials_frame(*fields)
    def test_retry_only_75(self):
        codes = iter([75, 75, 2]); waits = []
        self.assertEqual(supervise(lambda: next(codes), waits.append, lambda: 0), 2)
        self.assertEqual(waits, [1, 2])
    def test_backoff_cap(self):
        codes = iter([75]*9+[0]); waits = []
        self.assertEqual(supervise(lambda: next(codes), waits.append, lambda: 0), 0)
        self.assertEqual(waits, [1,2,4,8,16,32,60,60,60])
    def test_reset_after_long_session(self):
        codes = iter([75,75,0]); times = iter([0,1,2,400,401]); waits = []
        self.assertEqual(supervise(lambda: next(codes), waits.append, lambda: next(times)), 0)
        self.assertEqual(waits, [1,1])
    def test_no_retry_other_exit(self):
        for code in (0, 2, 130, -9):
            self.assertEqual(supervise(lambda: code, lambda _: self.fail('unexpected retry')), max(code, 2) if code<0 else code)
    def test_interrupted_child_is_reaped(self):
        child = Mock(returncode=None)
        child.communicate.side_effect = KeyboardInterrupt
        child.wait.side_effect = [subprocess.TimeoutExpired('fixture', 5), -9]
        with patch('supervise.subprocess.Popen', return_value=child):
            with self.assertRaises(KeyboardInterrupt): run_child([], b'', None, {})
        child.terminate.assert_called_once()
        child.kill.assert_called_once()
        self.assertEqual(child.wait.call_count, 2)
    def test_stop_signal(self):
        with self.assertRaises(KeyboardInterrupt): stop_signal(15, None)
    def test_real_child_pipe_and_exit(self):
        frame = credentials_frame('fixture', 'fixture-secret', 'id')
        code = run_child([sys.executable, '-c', 'import sys; sys.exit(75 if len(sys.stdin.buffer.read())==35 else 2)'], frame, None, {})
        self.assertEqual(code, 75)


if __name__ == '__main__': unittest.main()

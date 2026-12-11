"""Real committed R180 process, synthetic trading only. No broker, AI or Node-RED calls."""
import json
import os
import secrets
import selectors
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from export_status import export, publish, OPENER
from read_workspace_status import read, inspect

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TOKEN = secrets.token_hex(32)

def env(token=TOKEN):
    return {'PATH': os.environ['PATH'], 'R179_INTERNAL_TOKEN': token}

@contextmanager
def service(fixture):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
    proc = subprocess.Popen(['node', str(ROOT/'r180_technical/service.mjs')],
                            env={**env(), 'R179_FIXTURE': str(int(fixture)), 'R179_PORT': str(port)},
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        with selectors.DefaultSelector() as sel:
            sel.register(proc.stdout, selectors.EVENT_READ)
            if not sel.select(5):
                raise RuntimeError('R180_START_TIMEOUT')
            line = proc.stdout.readline().strip()
            if line != f'R180_READY {port} '+('FIXTURE' if fixture else 'UNQUALIFIED'):
                raise RuntimeError('R180_START_FAILED')
        yield port
    finally:
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=3)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=3)
        proc.stdout.close()

def post(port, path, body):
    # Test harness only: synthetic fixture endpoints, no broker endpoint.
    if path not in ('/fixture/candidate','/candidate/claim','/candidate/evaluate','/decision','/fixture/exit','/kill-switch'):
        raise ValueError('TEST_ROUTE')
    req = urllib.request.Request(f'http://127.0.0.1:{port}'+path, data=json.dumps(body).encode(),
          headers={'Authorization':'Bearer '+TOKEN,'Content-Type':'application/json'}, method='POST')
    with OPENER.open(req, timeout=5) as r: return json.load(r)

def report(port, path):
    publish(path, export(TOKEN, port)); return read(path)

class RealRuntime(unittest.TestCase):
    def test_disabled_runtime(self):
        with service(False) as port, tempfile.TemporaryDirectory() as d:
            p = Path(d)/'status.json'; x = report(port,p)
            self.assertEqual(x['classification'],'DISABLED_UNQUALIFIED')
            self.assertFalse(x['orders_authorized']); self.assertEqual(x['simulated_equity'],100)
            with self.assertRaises(urllib.error.HTTPError) as e: post(port,'/fixture/candidate',{})
            self.assertEqual(e.exception.code,403)
    def test_long_short_fixture_lifecycle(self):
        with service(True) as port, tempfile.TemporaryDirectory() as d:
            p=Path(d)/'status.json'; self.assertEqual(report(port,p)['classification'],'FIXTURE_DISABLED')
            for direction in (1,-1):
                c=post(port,'/fixture/candidate',{'direction':direction}); key={'id':c['id']}
                self.assertEqual(report(port,p)['classification'],'FIXTURE_PENDING')
                post(port,'/candidate/claim',key); post(port,'/candidate/evaluate',key)
                result=post(port,'/decision',key); self.assertEqual(result['status'],'FIXTURE_SHADOW_OPEN')
                self.assertEqual(result['plan']['direction'],direction)
                self.assertEqual(report(port,p)['classification'],'FIXTURE_POSITION')
                x=post(port,'/fixture/exit',{}); self.assertGreater(x['pnl'],0)
                self.assertEqual(report(port,p)['classification'],'FIXTURE_IDLE')
            self.assertGreater(report(port,p)['simulated_equity'],100)
    def test_kill_switch_retains_virtual_position_visibility(self):
        with service(True) as port, tempfile.TemporaryDirectory() as d:
            p=Path(d)/'status.json'; c=post(port,'/fixture/candidate',{}); key={'id':c['id']}
            for route in ('/candidate/claim','/candidate/evaluate','/decision'):post(port,route,key)
            post(port,'/kill-switch',{}); x=report(port,p)
            self.assertEqual(x['classification'],'FIXTURE_DISABLED'); self.assertTrue(x['virtual_position_present'])
    def test_wrong_token_replaces_report(self):
        with service(False) as port, tempfile.TemporaryDirectory() as d:
            p=Path(d)/'status.json'; report(port,p)
            r=subprocess.run([sys.executable,str(HERE/'export_status.py'),'--port',str(port),'--output',str(p)],env=env('y'*64),capture_output=True,timeout=5)
            self.assertEqual(r.returncode,2); self.assertEqual(read(p)['classification'],'HOLD')
    def test_stopped_service_and_restart(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'status.json'
            with service(True) as port: report(port,p)
            r=subprocess.run([sys.executable,str(HERE/'export_status.py'),'--port',str(port),'--output',str(p)],env=env(),capture_output=True,timeout=5)
            self.assertEqual(r.returncode,2);self.assertEqual(read(p)['classification'],'HOLD')
            with service(False) as new: self.assertEqual(report(new,p)['classification'],'DISABLED_UNQUALIFIED')
    def test_reader_rejects_stale_future_and_forged_authority(self):
        with service(False) as port, tempfile.TemporaryDirectory() as d:
            p=Path(d)/'status.json'; report(port,p); raw=json.loads(p.read_text())
            self.assertEqual(inspect(raw,raw['expires_at'])['classification'],'STALE')
            for change in ({'orders_authorized':True},{'broker_verified':True},{'observed_at':raw['observed_at']+100},{'secret':'unexpected'}):
                with self.assertRaises(ValueError):inspect({**raw,**change},raw['observed_at'])
            p.write_text('{"schema":"a","schema":"b"}')
            with self.assertRaises(ValueError):read(p)
            p.unlink(); p.symlink_to('/etc/passwd')
            with self.assertRaises(OSError):read(p)

if __name__ == '__main__':unittest.main(verbosity=2)

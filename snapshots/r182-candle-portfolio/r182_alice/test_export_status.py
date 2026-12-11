import json
import tempfile
import threading
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from export_status import export, validate, publish

TOKEN = 'x' * 32
STATE = dict(mode='FIXTURE', disabled=False, position=False, fixtureSession=True,
             brokerConnected=False, ordersEnabled=False, pending=0, virtualEquity=100,
             model='gpt-6-sol', secret='never export this')

class Tests(unittest.TestCase):
    def test_sanitized(self):
        self.assertNotIn('secret', validate(STATE))
    def test_mutation_guards(self):
        for change in (dict(ordersEnabled=True), dict(brokerConnected=True), dict(mode='LIVE'),
                       dict(model='unknown'), dict(pending=True), dict(virtualEquity=float('nan')),
                       dict(mode='UNQUALIFIED'), dict(position=0)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate({**STATE, **change})
    def test_unqualified(self):
        self.assertTrue(validate({**STATE, 'mode':'UNQUALIFIED', 'disabled':True, 'fixtureSession':False})['disabled'])
    def test_missing_token(self):
        with self.assertRaises(ValueError): export(None)
    def test_invalid_port(self):
        with self.assertRaises(ValueError): export(TOKEN, 0)
    def test_loopback_and_redirect(self):
        calls = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_GET(self):
                calls.append((self.path, self.headers.get('Authorization')))
                if len(calls) == 1:
                    self.send_response(200); self.send_header('Content-Type','application/json'); self.end_headers()
                    self.wfile.write(json.dumps(STATE).encode())
                else:
                    self.send_response(302); self.send_header('Location','/forbidden'); self.end_headers()
        with HTTPServer(('127.0.0.1', 0), Handler) as server:
            t = threading.Thread(target=server.serve_forever, daemon=True); t.start()
            try:
                report = export(TOKEN, server.server_port)
                self.assertFalse(report['orders_authorized']); self.assertFalse(report['broker_verified'])
                self.assertEqual(report['expires_at'] - report['observed_at'], 30)
                self.assertNotIn(TOKEN, json.dumps(report)); self.assertNotIn('secret', report['state'])
                with self.assertRaises(urllib.error.HTTPError): export(TOKEN, server.server_port)
                self.assertEqual(calls, [('/status','Bearer '+TOKEN)]*2)
            finally: server.shutdown(); t.join()
    def test_atomic_publication(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'status.json'; publish(p, {'status':'OFFLINE_STATUS_ONLY'}); publish(p, {'status':'HOLD'})
            self.assertEqual(json.loads(p.read_text()), {'status':'HOLD'})
            self.assertEqual(p.stat().st_mode & 0o777, 0o600)
            self.assertEqual(list(Path(d).iterdir()), [p])

if __name__ == '__main__': unittest.main(verbosity=2)

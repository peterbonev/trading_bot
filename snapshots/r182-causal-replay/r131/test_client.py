import socket
import tempfile
import threading
import unittest
from pathlib import Path
from client import Client,GatewayHold

class ClientTests(unittest.TestCase):
    def exchange(self,response,call):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'gateway.sock'
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
                server.bind(str(path));server.listen(1)
                requests=[]
                def run():
                    with server.accept()[0] as c:
                        requests.append(c.recv(4096))
                        c.sendall(response)
                t=threading.Thread(target=run);t.start()
                try:return call(Client(path)),requests
                finally:t.join(3)
    def test_positions(self):
        value,requests=self.exchange(b'OK\t7\tfalse\t1000\t0\ttrue\n',lambda c:c.positions())
        self.assertEqual(value,'OK\t7\tfalse\t1000\t0\ttrue')
        self.assertEqual(requests,[b'POSITIONS\n'])
    def test_submit_receipt_not_fill(self):
        value,requests=self.exchange(b'REQUEST_RETURNED_NOT_FILL\tB1\n',lambda c:c.submit('x','Label','EUR/USD','BUY',.001,0,1,1.0,1.2))
        self.assertTrue(value.startswith('REQUEST_RETURNED_NOT_FILL'))
        self.assertEqual(len(requests),1)
    def test_hold(self):
        with self.assertRaises(GatewayHold):self.exchange(b'HOLD\tOUTCOME_UNKNOWN_DO_NOT_RETRY\n',lambda c:c.close('x','B1'))
    def test_incomplete(self):
        with self.assertRaises(GatewayHold):self.exchange(b'OK',lambda c:c.account())
    def test_injection(self):
        with self.assertRaises(ValueError):Client('/unused').request('COMMAND','x\ny')
if __name__=='__main__':unittest.main()

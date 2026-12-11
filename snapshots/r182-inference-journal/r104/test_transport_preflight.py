import errno
import socket
import unittest
from contextlib import nullcontext
from r104.transport_preflight import probe, validated_host

HOST = 'example-api.dukascopy.com'  # fixture only, never contacted


class TransportTests(unittest.TestCase):
    def test_domain(self):
        self.assertEqual(validated_host('EXAMPLE-API.DUKASCOPY.COM'), HOST)

    def test_reject_other_targets(self):
        for host in ('dukascopy.com', 'evil.com', 'api.dukascopy.com.evil.com',
                     'https://api.dukascopy.com', 'api.dukascopy.com:10443',
                     'user@api.dukascopy.com', 'api..dukascopy.com',
                     '-api.dukascopy.com', 'api.dukascopy.com\n', '127.0.0.1'):
            with self.subTest(host=host), self.assertRaises(ValueError):
                validated_host(host)

    def test_fixed_port(self):
        def connect(address, timeout):
            self.assertEqual(address, (HOST, 10443))
            self.assertEqual(timeout, 5)
            return nullcontext()
        result = probe(HOST, connector=connect)
        self.assertEqual(result['direct_tcp'], 'PASS')
        self.assertEqual(result['authentication'], 'NOT_ATTEMPTED')

    def check_error(self, exc, status):
        def connect(*args, **kwargs):
            raise exc
        result = probe(HOST, connector=connect)
        self.assertEqual(result['direct_tcp'], status)
        self.assertEqual(result['authentication'], 'NOT_ATTEMPTED')
        self.assertNotIn('private detail', str(result))

    def test_dns(self):
        self.check_error(socket.gaierror(-3, 'private detail'), 'DNS_FAILED')

    def test_timeout(self):
        self.check_error(TimeoutError('private detail'), 'TIMEOUT')

    def test_refused(self):
        self.check_error(ConnectionRefusedError(errno.ECONNREFUSED, 'private detail'), 'REFUSED')

    def test_os_error(self):
        self.check_error(OSError(errno.ENETUNREACH, 'private detail'), 'OS_ERROR')

    def test_invalid_timeout(self):
        for timeout in (0, -1, 31, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                probe(HOST, timeout, connector=lambda *args: self.fail('unexpected connection'))


if __name__ == '__main__':
    unittest.main()

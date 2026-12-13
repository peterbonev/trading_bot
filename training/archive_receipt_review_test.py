import unittest
from archive_receipt_review import canonical, sha, verify


class Test(unittest.TestCase):
    def setUp(self):
        self.raw = b'archive fixture'
        self.evidence = b'declared review fixture'
        self.url = 'https://example.invalid/archive'
        self.r = dict(request='local-import:archive.bin', provider='dukascopy',
                      symbol='EURUSD', sha256=sha(self.raw), bytes=len(self.raw),
                      execution_qualified=False)
        self.v = dict(schema='TBIMPORTREVIEW01', receipt_sha256=sha(canonical(self.r)),
                      raw_sha256=sha(self.raw), provider='dukascopy', symbol='EURUSD',
                      original_request=self.url, evidence_sha256=sha(self.evidence),
                      terms_reviewed=True)

    def check(self):
        return verify(self.r, self.raw, self.v, self.evidence, self.url)

    def test_valid(self):
        self.assertEqual(self.check(), sha(canonical(self.v)))

    def test_changed_raw(self):
        self.raw += b'x'
        with self.assertRaises(ValueError): self.check()

    def test_changed_receipt(self):
        self.r['request'] = 'local-import:other.bin'
        with self.assertRaises(ValueError): self.check()

    def test_changed_evidence(self):
        self.evidence += b'x'
        with self.assertRaises(ValueError): self.check()

    def test_wrong_request(self):
        self.url += '/wrong'
        with self.assertRaises(ValueError): self.check()

    def test_wrong_scope(self):
        self.v['symbol'] = 'XAUUSD'
        with self.assertRaises(ValueError): self.check()

    def test_unreviewed(self):
        self.v['terms_reviewed'] = False
        with self.assertRaises(ValueError): self.check()

    def test_not_local(self):
        self.r['request'] = self.url
        self.v['receipt_sha256'] = sha(canonical(self.r))
        with self.assertRaises(ValueError): self.check()


if __name__ == '__main__': unittest.main()

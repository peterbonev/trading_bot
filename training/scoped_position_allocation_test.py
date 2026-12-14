"""Synthetic tests only; no live account or market data."""
import copy
import unittest
from demo_position_reconciliation import pin
from scoped_execution_journal import scope_pin
from scoped_position_allocation import reconstruct, reconcile

SCOPE = dict(schema='TBDEMOJOURNALSCOPE02', environment='demo',
             broker='synthetic', account_alias='A', journal_id='fixture')
def intent(seq, oid, side, quantity):
    return dict(seq=seq, order_id=oid, kind='INTENT', symbol='EURUSD',
                side=side, quantity=quantity)
def ack(seq, oid):
    return dict(seq=seq, order_id=oid, kind='ACK_ACCEPT')
def fill(seq, oid, fid, quantity, price):
    return dict(seq=seq, order_id=oid, kind='FILL', fill_id=fid,
                quantity=quantity, price=price)
def allocation(fid, pid, kind, quantity):
    return dict(fill_id=fid, position_id=pid, kind=kind, quantity=quantity)
def head(events, scope=SCOPE):
    h = scope_pin(scope)
    for event in events:
        h = pin(dict(prev=h, event=event))
    return h
def ap(events, allocations, scope=SCOPE):
    return pin(dict(scope_sha256=scope_pin(scope), head=head(events, scope),
                    allocations=allocations))

class Tests(unittest.TestCase):
    def setUp(self):
        self.events = [intent(1, 1, 'LONG', '4'), ack(2, 1),
                       fill(3, 1, 1, '2', '10'), fill(4, 1, 2, '2', '12'),
                       intent(5, 2, 'SHORT', '1'), ack(6, 2),
                       fill(7, 2, 3, '1', '13')]
        self.alloc = [allocation(1, 10, 'OPEN', '2'),
                      allocation(2, 10, 'OPEN', '2'),
                      allocation(3, 10, 'CLOSE', '1')]
    def state(self):
        return reconstruct(SCOPE, self.events, head(self.events), self.alloc,
                           ap(self.events, self.alloc))
    def snapshot(self):
        return dict(schema='TBDEMOINVENTORY01', environment='demo',
                    broker='synthetic', account_alias='A', complete=True,
                    observed_ms=1000, watermark=len(self.events),
                    positions=[dict(position_id=10, symbol='EURUSD', side='LONG',
                                    quantity='3', entry='11', sl='9', tp='15')])
    def review(self, observed):
        return reconcile(SCOPE, self.events, head(self.events), self.alloc,
                         ap(self.events, self.alloc), observed, pin(observed), 1000, 100)
    def test_partial_close_and_average(self):
        self.assertEqual(self.state()['positions'][10], ('EURUSD', 'LONG', 3, 33))
        r = self.review(self.snapshot())
        self.assertTrue(r['inventory_matches'])
        self.assertFalse(r['protection_values_verified'])
        self.assertFalse(r['order_authorized'])
    def test_reversal_split(self):
        self.events += [intent(8, 3, 'SHORT', '5'), ack(9, 3),
                        fill(10, 3, 4, '5', '14')]
        self.alloc += [allocation(4, 10, 'CLOSE', '3'),
                       allocation(4, 11, 'OPEN', '2')]
        self.assertEqual(self.state()['positions'], {11: ('EURUSD', 'SHORT', 2, 28)})
        self.alloc[-1]['position_id'] = 10
        with self.assertRaises(ValueError):
            self.state()
    def test_missing_extra_overfill(self):
        for rows in (self.alloc[:-1], self.alloc + [self.alloc[-1]],
                     self.alloc[:-1] + [allocation(3, 10, 'CLOSE', '2')]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                reconstruct(SCOPE, self.events, head(self.events), rows,
                            ap(self.events, rows))
    def test_wrong_fill_or_side(self):
        self.alloc[-1]['fill_id'] = 2
        with self.assertRaises(ValueError):
            self.state()
        self.alloc[-1]['fill_id'] = 3
        self.alloc[-1]['kind'] = 'OPEN'
        with self.assertRaises(ValueError):
            self.state()
    def test_pins(self):
        with self.assertRaises(ValueError):
            reconstruct(SCOPE, self.events, head(self.events), self.alloc, '0'*64)
        with self.assertRaises(ValueError):
            reconstruct(dict(SCOPE, account_alias='B'), self.events,
                        head(self.events), self.alloc, ap(self.events, self.alloc))
    def test_snapshot_mismatch(self):
        for field, value in [('entry', '10'), ('quantity', '4'), ('sl', None)]:
            observed = self.snapshot()
            observed['positions'][0][field] = value
            self.assertEqual(self.review(observed)['status'], 'HOLD_MISMATCH')
        observed = self.snapshot()
        observed['positions'] = []
        self.assertEqual(self.review(observed)['missing'], [10])
    def test_snapshot_scope_freshness(self):
        for field, value in [('account_alias', 'B'), ('watermark', 1),
                             ('observed_ms', 899), ('complete', False)]:
            observed = self.snapshot()
            observed[field] = value
            with self.assertRaises(ValueError):
                self.review(observed)
    def test_unresolved_order(self):
        self.events.append(intent(8, 3, 'LONG', '1'))
        self.assertEqual(self.review(self.snapshot())['unresolved'], [3])
        self.assertFalse(self.review(self.snapshot())['inventory_matches'])

if __name__ == '__main__':
    unittest.main()

"""Offline incremental allocation over independently retained journal receipts."""
from fractions import Fraction
from demo_execution_journal import Ledger, canonical, LIMIT
from demo_position_reconciliation import need, pin, price, uint
from scoped_execution_journal import scope_pin


def step_pin(previous, receipt, rows):
    return pin(dict(schema='TBPOSITIONSTEP01', previous=previous,
                    receipt=receipt, allocations=rows))


class Cursor:
    def __init__(self, scope):
        self._scope = scope_pin(scope)
        self._ledger = Ledger()
        self._ledger.head = self._scope
        self._head = pin(dict(schema='TBPOSITIONGENESIS01', scope=self._scope))
        self._positions = {}
        self._retired = set()
        self._poisoned = False

    @property
    def head(self):
        return self._head

    def advance(self, event, receipt, rows, trusted_step):
        """Apply one new durable receipt; caller retains independent step pin.

        Reject duplicates and gaps. Invalid input does not mutate position state.
        A failure during commit poisons the cursor; replay from genesis required.
        """
        l = self._ledger
        need(not self._poisoned, 'cursor poisoned')
        need(type(event) is dict and uint(event['seq']) and event['seq']==l.seq+1,
             'event sequence')
        h = pin(dict(prev=l.head, event=event))
        expected = dict(scope_sha256=self._scope, head=h, sequence=event['seq'],
                        appended=True, order_authorized=False, production_qualified=False)
        need(canonical(receipt)==canonical(expected), 'receipt mismatch')
        need(type(rows) is list and len(rows)<=256 and len(canonical(rows))<=LIMIT,
             'allocation budget')
        need(trusted_step==step_pin(self._head, receipt, rows), 'allocation step pin')
        updates = {}
        if event['kind']=='FILL':
            order = l.orders.get(event['order_id'])
            need(order is not None, 'unknown order')
            symbol, side = order['symbol'], order['side']
            remaining = Fraction(price(event['quantity']))
            execution_price = Fraction(price(event['price']))
            opened = False
            for row in rows:
                need(type(row) is dict and set(row)=={'fill_id','position_id','kind','quantity'},
                     'allocation fields')
                pid = row['position_id']
                need(uint(pid) and uint(row['fill_id']) and row['fill_id']==event['fill_id'],
                     'allocation identity')
                qty = Fraction(price(row['quantity']))
                need(qty<=remaining, 'allocation overfill')
                old = updates.get(pid, self._positions.get(pid))
                if row['kind']=='OPEN':
                    need(pid not in self._retired and not (pid in updates and old is None),
                         'retired position')
                    need(old is None or old[:2]==(symbol,side), 'open scope')
                    q,b = old[2:] if old else (Fraction(0),Fraction(0))
                    updates[pid] = (symbol,side,q+qty,b+qty*execution_price)
                    opened = True
                elif row['kind']=='CLOSE':
                    need(not opened and old is not None and old[0]==symbol and old[1]!=side
                         and qty<=old[2], 'close scope or ordering')
                    q = old[2]-qty
                    updates[pid] = (old[0],old[1],q,old[3]*q/old[2]) if q else None
                else:
                    raise ValueError('allocation kind')
                remaining -= qty
            need(remaining==0, 'missing allocation')
        else:
            need(not rows, 'allocation on nonfill')
        # Ledger validation may raise; conservatively poison on any commit failure.
        self._poisoned = True
        need(l.apply(event), 'duplicate event')
        for pid, row in updates.items():
            if row is None:
                self._positions.pop(pid, None)
                self._retired.add(pid)
            else:
                self._positions[pid] = row
        l.head = h
        self._head = trusted_step
        self._poisoned = False
        return dict(scope_sha256=self._scope, journal_head=h, allocation_head=self._head,
                    sequence=l.seq, order_authorized=False, production_qualified=False)

    def status(self, trusted_journal_head, trusted_allocation_head):
        need(not self._poisoned and self._ledger.head==trusted_journal_head
             and self._head==trusted_allocation_head, 'cursor head mismatch')
        return dict(scope_sha256=self._scope, head=self._ledger.head,
                    allocation_head=self._head, sequence=self._ledger.seq,
                    positions=self._positions.copy(), unresolved=self._ledger.result()['unresolved'],
                    execution_qualified=False, order_authorized=False, production_qualified=False)

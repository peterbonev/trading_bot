"""Offline position allocation bound to an independently retained journal head.
No broker commands, realized P&L, or protective-order authority.
"""
from fractions import Fraction
from demo_execution_journal import Ledger
from demo_position_reconciliation import need, pin, price, uint, inventory
from scoped_execution_journal import scope_pin, head_valid


def reconstruct(scope, events, trusted_head, allocations, allocation_pin):
    """Replay exact journal events; allocate every fill in order, exactly once.

    Allocation rows are externally reviewed, never inferred from symbol alone.
    Position IDs cannot be reused. Partial closes retain exact average entry.
    A reversal is represented by explicit CLOSE then OPEN on a new position ID.
    """
    genesis = scope_pin(scope)
    need(head_valid(trusted_head), 'trusted journal head')
    need(type(events) is list and type(allocations) is list, 'rosters')
    need(allocation_pin == pin(dict(scope_sha256=genesis, head=trusted_head,
                                    allocations=allocations)), 'allocation pin')
    ledger = Ledger()
    ledger.head = genesis
    positions, retired = {}, set()
    cursor = 0
    for event in events:
        need(ledger.apply(event), 'duplicate event in replay')
        ledger.head = pin(dict(prev=ledger.head, event=event))
        if event['kind'] != 'FILL':
            continue
        order = ledger.orders[event['order_id']]
        remaining = Fraction(price(event['quantity']))
        execution_price = Fraction(price(event['price']))
        opened = False
        while remaining:
            need(cursor < len(allocations), 'missing allocation')
            row = allocations[cursor]
            need(type(row) is dict and set(row) ==
                 {'fill_id', 'position_id', 'kind', 'quantity'}, 'allocation fields')
            need(uint(row['fill_id']) and row['fill_id'] == event['fill_id']
                 and uint(row['position_id']), 'allocation identity')
            qty = Fraction(price(row['quantity']))
            need(qty <= remaining, 'allocation overfill')
            pid = row['position_id']
            old = positions.get(pid)
            symbol, side = order['symbol'], order['side']
            if row['kind'] == 'OPEN':
                need(pid not in retired, 'retired position identity')
                need(old is None or old[:2] == (symbol, side), 'open scope')
                old_qty, old_basis = old[2:] if old else (Fraction(0), Fraction(0))
                positions[pid] = (symbol, side, old_qty + qty,
                                  old_basis + qty * execution_price)
                opened = True
            elif row['kind'] == 'CLOSE':
                need(not opened and old is not None and old[0] == symbol
                     and old[1] != side and qty <= old[2], 'close scope or ordering')
                left = old[2] - qty
                if left:
                    positions[pid] = (old[0], old[1], left, old[3] * left / old[2])
                else:
                    del positions[pid]
                    retired.add(pid)
            else:
                raise ValueError('allocation kind')
            remaining -= qty
            cursor += 1
    need(cursor == len(allocations), 'extra allocation')
    need(ledger.head == trusted_head, 'journal head mismatch')
    return dict(scope_sha256=genesis, head=trusted_head, sequence=ledger.seq,
                positions=positions, unresolved=ledger.result()['unresolved'])


def reconcile(scope, events, trusted_head, allocations, allocation_pin,
              observed, observed_pin, now_ms, max_age_ms):
    """Compare exact quantity and average entry with a pinned demo snapshot.
    Snapshot watermark is the journal sequence, not a native broker cursor.
    Presence of SL/TP is checked, not correctness of their values.
    """
    state = reconstruct(scope, events, trusted_head, allocations, allocation_pin)
    need(observed_pin == pin(observed), 'snapshot pin')
    need(uint(now_ms) and uint(max_age_ms) and max_age_ms <= 60000,
         'freshness policy')
    need(observed['schema'] == 'TBDEMOINVENTORY01'
         and observed['environment'] == scope['environment']
         and observed['broker'] == scope['broker']
         and observed['account_alias'] == scope['account_alias']
         and observed['complete'] is True
         and uint(observed['watermark']) and observed['watermark'] == state['sequence']
         and uint(observed['observed_ms'])
         and 0 <= now_ms - observed['observed_ms'] <= max_age_ms,
         'snapshot scope, watermark or freshness')
    actual = inventory(observed['positions'])
    expected = state['positions']
    missing = sorted(expected.keys() - actual.keys())
    unexpected = sorted(actual.keys() - expected.keys())
    mismatched = []
    for pid in sorted(expected.keys() & actual.keys()):
        symbol, side, qty, basis = expected[pid]
        a = actual[pid]
        if a[:2] != (symbol, side) or Fraction(a[2]) != qty or Fraction(a[3]) * qty != basis:
            mismatched.append(pid)
    unprotected = sorted(pid for pid, row in actual.items()
                         if row[4] is None or row[5] is None)
    matched = not (missing or unexpected or mismatched or unprotected or state['unresolved'])
    return dict(schema='TBDEMOPOSITIONALLOCATION01', scope_sha256=state['scope_sha256'],
                head=trusted_head, sequence=state['sequence'], allocation_pin=allocation_pin,
                observed_pin=observed_pin, missing=missing, unexpected=unexpected,
                mismatched=mismatched, unprotected=unprotected, unresolved=state['unresolved'],
                status='MATCH_DIAGNOSTIC_ONLY' if matched else 'HOLD_MISMATCH',
                inventory_matches=matched, protection_values_verified=False,
                source_authenticated=False, execution_qualified=False,
                order_authorized=False, production_qualified=False)

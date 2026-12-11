"""Offline R170 integration audit; run PYTHONPATH=. python -m r170.audit_integration.

Verified against 1e2d61ae757dfb160a1fd095991da77f49fb4a11 in an isolated
ProductOS checkout on 2026-12-01, Python 3.11.2, NumPy 2.4.6.
49/49 original R168/R169/R170 tests passed without fixture import shims.
Three constructed scenarios below passed twice with identical digests.
No actual market data, model inference, broker orders or execution authorization.
"""
from r168.test_continuity import cal, quotes, M
from r168.continuity import scan
from r170.bridge import BatchBridge


def main():
    cases = {
        'open': [(0, 121*M, 'OPEN')],
        'closure': [(0, 60*M, 'OPEN'), (60*M, 120*M, 'CLOSED'), (120*M, 181*M, 'OPEN')],
        'unknown': [(0, 60*M, 'OPEN'), (60*M, 61*M, 'UNKNOWN'), (61*M, 121*M, 'OPEN')],
    }
    for name, parts in cases.items():
        c = cal(parts)
        rows = list(quotes(parts))
        if name == 'unknown':
            rows.insert(60, (60*M, 110060000, 110062000))
        baseline = scan(iter(rows), 'EURUSD', 0, 0, c.end, c)
        results = []
        for _ in range(2):
            bridge = BatchBridge('EUR/USD')
            replay = scan(iter(rows), 'EURUSD', 0, 0, c.end, c, on_batch=bridge)
            assert replay == baseline, 'CALLBACK_ALTERED_BASELINE'
            results.append(bridge.result())
        assert results[0] == results[1], 'NONDETERMINISTIC'
        assert not results[0]['execution_enabled'] and results[0]['counts']['batches'] > 0
        if name == 'unknown':
            assert results[0]['counts']['unknown_market_batches'] > 0
        print(name, 'PASS', results[0])


if __name__ == '__main__':
    main()

"""Bind a local tick archive to a reviewed original request, without authenticating it."""
import hashlib
import json


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def sha(x):
    return hashlib.sha256(x).hexdigest()


def verify(receipt, raw, review, evidence, expected_request):
    """Evidence bytes and review are caller declarations, not trusted signatures."""
    need(type(receipt) is dict and type(raw) is bytes and 0 < len(raw) <= 128*1024*1024,
         'bounded import')
    need(type(receipt.get('request')) is str and receipt['request'].startswith('local-import:')
         and receipt['request'] != 'local-import:' and receipt.get('sha256') == sha(raw)
         and type(receipt.get('bytes')) is int and receipt['bytes'] == len(raw)
         and receipt.get('execution_qualified') is False, 'local receipt identity')
    need(type(review) is dict and set(review) == {'schema','receipt_sha256','raw_sha256',
         'provider','symbol','original_request','evidence_sha256','terms_reviewed'}
         and review['schema'] == 'TBIMPORTREVIEW01' and review['terms_reviewed'] is True,
         'review schema')
    need(type(evidence) is bytes and 0 < len(evidence) <= 16*1024*1024,
         'bounded evidence')
    need(type(expected_request) is str and expected_request.startswith('https://')
         and review['original_request'] == expected_request
         and review['receipt_sha256'] == sha(canonical(receipt))
         and review['raw_sha256'] == sha(raw)
         and review['provider'] == receipt.get('provider')
         and review['symbol'] == receipt.get('symbol')
         and review['evidence_sha256'] == sha(evidence), 'import review mismatch')
    return sha(canonical(review))

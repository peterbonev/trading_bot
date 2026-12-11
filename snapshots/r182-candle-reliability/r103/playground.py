"""Attended, read-only cTrader Playground authentication. No credential persistence."""
import argparse
import getpass
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def credentials(environ, ask, hidden):
    client = (environ.get('CTRADER_CLIENT_ID') or ask('Approved application client ID: ')).strip()
    secret = environ.get('CTRADER_CLIENT_SECRET') or hidden('Application secret: ')
    access = environ.get('CTRADER_ACCESS_TOKEN') or hidden('Playground access token: ')
    expected = environ.get('CTRADER_ACCOUNT_ID') or ask('Pepperstone demo account ID (blank if unique): ').strip() or None
    if not client or not secret or not access:
        raise ValueError('application credentials and access token required')
    return client, secret, access, expected


def verify(client, secret, access, expected, session_factory, token_factory):
    """Use the existing R102-corrected R101 session, never send an order."""
    result = dict(kind='R103_CTRADER_PLAYGROUND1', stage='DEMO_HANDSHAKE',
                  decision='HOLD', authenticated_demo=False, read_only_request=False,
                  orders_sent=0)
    try:
        with session_factory(client, secret, token_factory(access, '', float('inf')), expected) as session:
            result['authenticated_demo'] = True
            result['stage'] = 'TRADER_READ'
            session.call(2121, {'ctidTraderAccountId': session.account})
            result['read_only_request'] = True
        result.update(stage='COMPLETE', decision='AUTHENTICATED_DEMO_PASS')
    except Exception:
        # Broker and transport exceptions can contain sensitive URLs or payloads.
        pass
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, help='Optional new file for sanitized status only')
    args = p.parse_args()
    sys.path.insert(0, str(ROOT))
    from r101.ctrader_auth import Session, Tokens
    if not sys.stdin.isatty() and not all(os.getenv(k) for k in ('CTRADER_CLIENT_ID','CTRADER_CLIENT_SECRET','CTRADER_ACCESS_TOKEN','CTRADER_ACCOUNT_ID')):
        print('Use an interactive terminal or securely inject all required settings.', file=sys.stderr)
        return 2
    try:
        c,s,a,e = credentials(os.environ,input,getpass.getpass)
        result = verify(c,s,a,e,Session,Tokens)
    except Exception:
        result = dict(kind='R103_CTRADER_PLAYGROUND1',stage='CREDENTIAL_INPUT',decision='HOLD',authenticated_demo=False,read_only_request=False,orders_sent=0)
    encoded = json.dumps(result, indent=2)
    if args.output is not None:
        with args.output.open('x') as out:
            out.write(encoded+'\n')
    print(encoded)
    return 0 if result['decision']=='AUTHENTICATED_DEMO_PASS' else 2


if __name__ == '__main__':
    raise SystemExit(main())

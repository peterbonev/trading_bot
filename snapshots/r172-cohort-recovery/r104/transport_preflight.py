"""Credential-free direct TCP check of one SDK-selected Dukascopy API host."""
import argparse
import json
import re
import socket
import time

PORT = 10443
LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z')


def validated_host(value):
    host = value.lower()
    if (len(host) > 253 or not host.endswith('.dukascopy.com')
            or not all(LABEL.fullmatch(label) for label in host.split('.'))):
        raise ValueError('supply the bare Dukascopy API hostname from the SDK log')
    return host


def probe(host, timeout=5, connector=socket.create_connection):
    host = validated_host(host)
    if not 0 < timeout <= 30:
        raise ValueError('timeout must be in (0, 30] seconds')
    result = dict(kind='R104D_DIRECT_TCP1', host=host, port=PORT,
                  direct_tcp='NOT_VERIFIED', authentication='NOT_ATTEMPTED')
    start = time.monotonic()
    try:
        with connector((host, PORT), timeout=timeout):
            result['direct_tcp'] = 'PASS'
    except socket.gaierror as exc:
        result.update(direct_tcp='DNS_FAILED', errno=exc.errno)
    except TimeoutError:
        result['direct_tcp'] = 'TIMEOUT'
    except ConnectionRefusedError as exc:
        result.update(direct_tcp='REFUSED', errno=exc.errno)
    except OSError as exc:
        result.update(direct_tcp='OS_ERROR', errno=exc.errno)
    result['elapsed_ms'] = round((time.monotonic() - start) * 1000)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--api-host', required=True, help='Exact bare hostname selected by official SDK; do not paste entire log')
    parser.add_argument('--timeout', type=float, default=5)
    args = parser.parse_args()
    try:
        result = probe(args.api_host, args.timeout)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return 0 if result['direct_tcp'] == 'PASS' else 2


if __name__ == '__main__':
    raise SystemExit(main())

"""Credential-free demo endpoint and dependency check; no account or order access."""
import importlib.util
import json
import shutil
import socket
import ssl
from datetime import datetime, timezone

ENDPOINTS = {'pepperstone_ctrader_demo': ('demo.ctraderapi.com', 5036),
             'dukascopy_jforex_bootstrap': ('platform.dukascopy.com', 443),
             'dukascopy_reference_feed': ('datafeed.dukascopy.com', 443)}


def probe(host, port):
    out = {'host': host, 'port': port, 'dns': False, 'tcp': False, 'tls': False}
    try:
        addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        out['dns'] = bool(addresses)
        with socket.create_connection((host, port), timeout=5) as conn:
            out['tcp'] = True
            with ssl.create_default_context().wrap_socket(conn, server_hostname=host) as tls:
                out['tls'] = True
                out['tls_version'] = tls.version()
    except (OSError, ssl.SSLError) as exc:
        out['error'] = type(exc).__name__
        out['errno'] = exc.errno
        out['message'] = str(exc)
    return out


def main():
    result = {'at_utc': datetime.now(timezone.utc).isoformat(),
              'endpoints': {name: probe(*endpoint) for name, endpoint in ENDPOINTS.items()},
              'dependencies': {name: importlib.util.find_spec(name) is not None
                               for name in ('websocket', 'numpy', 'onnxruntime')},
              'executables': {name: shutil.which(name) is not None for name in ('java', 'mvn', 'git')},
              'authenticated_accounts': 0, 'orders_sent': 0,
              'note': 'TLS reachability does not establish authentication or market-data access.'}
    print(json.dumps(result, indent=2))
    return 0 if all(result['endpoints'][k]['tls'] for k in ('pepperstone_ctrader_demo', 'dukascopy_jforex_bootstrap')) else 2


if __name__ == '__main__':
    raise SystemExit(main())

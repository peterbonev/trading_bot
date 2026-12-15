"""Linux offline signer IPC; deploy under a separate trust principal.

The reviewer provisions the key, current record and independent client floor.
The service has no endpoint for enrollment or advancing generations.
"""
import argparse
import json
import os
import socket
import stat
import struct
import time
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from retention_pin_authority import canonical, need, pin, record, signing_bytes
from retention_monotonic_state import read_current

LIMIT = 4096


def _remaining(deadline):
    left = deadline - time.monotonic()
    need(left > 0, 'authority IPC deadline')
    return left


def _receive(conn, deadline):
    raw = b''
    while b'\n' not in raw:
        conn.settimeout(_remaining(deadline))
        chunk = conn.recv(min(1024, LIMIT+1-len(raw)))
        need(chunk and len(raw)+len(chunk) <= LIMIT, 'authority IPC length')
        raw += chunk
    need(raw.endswith(b'\n') and raw.count(b'\n') == 1, 'authority IPC framing')
    obj = json.loads(raw)
    need(canonical(obj)+b'\n' == raw, 'authority IPC canonical wire')
    return obj


def _send(conn, obj, deadline):
    raw = canonical(obj)+b'\n'
    need(len(raw) <= LIMIT, 'authority IPC length')
    conn.settimeout(_remaining(deadline))
    conn.sendall(raw)


def _peer_uid(conn):
    return struct.unpack('3i', conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize('3i')))[1]


def _private_read(path, limit):
    fd = os.open(path, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        st = os.fstat(f.fileno())
        need(stat.S_ISREG(st.st_mode) and st.st_uid == os.geteuid() and st.st_mode & 0o077 == 0, 'authority private file ownership/mode')
        raw = f.read(limit+1)
    need(0 < len(raw) <= limit, 'authority private file size')
    return raw


class SocketProvider:
    def __init__(self, path, authority_uid):
        need(type(authority_uid) is int and authority_uid >= 0, 'authority uid')
        self.path, self.uid = str(path), authority_uid

    def __call__(self, scope, challenge, purpose):
        deadline = time.monotonic()+5
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
            conn.settimeout(_remaining(deadline))
            conn.connect(self.path)
            need(_peer_uid(conn) == self.uid, 'authority IPC peer uid')
            _send(conn, dict(scope=scope,challenge=challenge,purpose=purpose),deadline)
            obj = _receive(conn,deadline)
        need(type(obj) is dict and set(obj) == {'record','signature'}, 'authority IPC response')
        need(type(obj['signature']) is str and len(obj['signature']) == 128, 'authority IPC signature')
        return obj['record'], bytes.fromhex(obj['signature'])


def serve(path, key_path, record_path, client_uid, *, count=0, protected_state=None, record_loader=None):
    """Never signs a record supplied by the requester. Trusted directory required."""
    need(sum(x is not None for x in (record_path, protected_state, record_loader)) == 1, 'exactly one authority state source')
    key = Ed25519PrivateKey.from_private_bytes(_private_read(key_path,32))
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
        # Never unlink a pre-existing endpoint. Supervisor owns crash cleanup.
        server.bind(str(path))
        try:
            os.chmod(path,0o660)
            server.listen(8)
            remaining = count
            while count == 0 or remaining > 0:
                conn,_ = server.accept()
                if count: remaining -= 1
                with conn:
                    try:
                        need(_peer_uid(conn) == client_uid, 'authority IPC client uid')
                        deadline=time.monotonic()+5
                        req=_receive(conn,deadline)
                        need(type(req) is dict and set(req)=={'scope','challenge','purpose'},'authority IPC request')
                        if record_loader is not None:
                            row=record_loader()
                        elif protected_state is not None:
                            row=read_current(protected_state)
                        else:
                            raw=_private_read(record_path,LIMIT)
                            row=json.loads(raw)
                            expected=record(row['scope'],row['heads'],row['generation'],row['review_sha256'],row['roster_sha256'])
                            need(row==expected and raw==canonical(expected),'authority current record')
                        need(row['scope']==req['scope'],'authority current scope')
                        signed=key.sign(signing_bytes(row,req['challenge'],req['purpose']))
                        _send(conn,dict(record=row,signature=signed.hex()),deadline)
                    except (ValueError,TypeError,KeyError,OSError):
                        # Close without a grant. No fallback or automatic enrollment.
                        continue
        finally:
            os.unlink(path)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--socket',required=True);p.add_argument('--key',required=True)
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument('--record');source.add_argument('--protected-state')
    p.add_argument('--client-uid',type=int,required=True)
    args=p.parse_args();serve(args.socket,args.key,args.record,args.client_uid,protected_state=args.protected_state)

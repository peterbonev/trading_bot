"""Signer with a reviewer-owned current/floor pair; separate Linux principal."""
import argparse
import os
from retention_authority_ipc import serve
from retention_monotonic_store import current_record
from retention_pin_authority import need


def run(socket, key, current, floor, reviewer_uid, client_uid):
    need(len({os.geteuid(), reviewer_uid, client_uid}) == 3, 'three distinct principals required')
    serve(socket, key, None, client_uid,
          record_loader=lambda: current_record(current, floor, reviewer_uid))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('socket','key','current','floor'): p.add_argument('--'+arg, required=True)
    for arg in ('reviewer-uid','client-uid'): p.add_argument('--'+arg, type=int, required=True)
    a = p.parse_args()
    run(a.socket,a.key,a.current,a.floor,a.reviewer_uid,a.client_uid)

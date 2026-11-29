#!/usr/bin/env python3
"""One JVM at a time; block on exit, retry only explicit transport status 75."""
import argparse
import getpass
import os
from pathlib import Path
import struct
import signal
import subprocess
import sys
import tempfile
import time
import warnings

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'r114d'))
import run_persistent as build
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'r114f'))
from account_lease import account_lease, LeaseBusy

RETRY = 75


def credentials_frame(user, password, account):
    fields = [s.encode('utf-8') for s in (user, password, account)]
    if any(not s or len(s) > 4096 or b'\x00' in s for s in fields):
        raise ValueError('invalid credential field length')
    return b''.join(struct.pack('>I', len(s)) + s for s in fields)


def run_child(command, frame, cwd, env, lease_fd=None, quiet=False, timeout=None):
    child = subprocess.Popen(command, stdin=subprocess.PIPE, cwd=cwd, env=env,
                             start_new_session=True, pass_fds=() if lease_fd is None else (lease_fd,),
                             stdout=subprocess.DEVNULL if quiet else None,
                             stderr=subprocess.DEVNULL if quiet else None)
    try:
        child.communicate(input=frame, timeout=timeout)
        return child.returncode
    finally:
        # Do not start a replacement until this JVM has exited and been reaped.
        if child.returncode is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def supervise(run, sleep=time.sleep, clock=time.monotonic):
    delay = 1
    while True:
        started = clock()
        code = run()  # blocks for the lifetime of the child; no polling
        if code != RETRY:
            return code if code >= 0 else 2
        if clock() - started >= 300:
            delay = 1
        print('RECOVERY_RESTART_AFTER_SECONDS', delay, flush=True)
        sleep(delay)  # outage-only backoff after an explicitly retryable child exit
        delay = min(delay * 2, 60)


def stop_signal(signum, frame):
    # Let the active child's finally block reap it before the supervisor exits.
    raise KeyboardInterrupt


CREDENTIAL_KEYS = ('DUKASCOPY_DEMO_USERNAME', 'DUKASCOPY_DEMO_PASSWORD', 'DUKASCOPY_DEMO_ACCOUNT_ID')


def environment_credentials():
    values = tuple(os.environ.pop(key, '') for key in CREDENTIAL_KEYS)
    if not all(values):
        raise ValueError('demo secret configuration incomplete')
    return values


def qualification_result(session, code):
    if code == 0:
        try:
            if (Path(session) / 'qualification.status').read_text() == 'AUTHENTICATED_DEMO_PASS\n':
                return 0
        except OSError:
            pass
    return 2


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--sdk', type=Path)
    src.add_argument('--deps', type=Path)
    p.add_argument('--prefer-ipv6', action='store_true')
    p.add_argument('--qualify-auth', action='store_true', help='one bounded demo qualification process; no supervisor retries or orders')
    p.add_argument('--credentials-env', action='store_true', help='explicitly use injected demo secrets; suppress raw SDK output')
    a = p.parse_args(argv)
    if os.name != 'posix' or (not a.credentials_env and not all(s.isatty() for s in (sys.stdin, sys.stdout, sys.stderr))):
        p.error('private POSIX terminal required')
    os.umask(0o077)
    env = build.clean_env(a.prefer_ipv6)
    repo = Path(__file__).resolve().parents[1]
    try:
        if a.credentials_env:
            user, password, account = environment_credentials()
        java, javac = build.java_tools()
        with tempfile.TemporaryDirectory(prefix='jforex-r114e-') as tmp:
            work = Path(tmp)
            deps = a.deps.resolve() if a.deps else build.resolve(a.sdk.resolve(), work, env)
            cp = build.compile_sources(repo, work, deps, javac, env)
            # Keep credentials in process memory only. Required identity pin survives JVM replacement.
            if not a.credentials_env:
                user = input('JForex demo login: ')
                account = input('Expected demo account ID: ')
                with warnings.catch_warnings():
                    warnings.simplefilter('error', getpass.GetPassWarning)
                    password = getpass.getpass('Demo password: ')
            frame = credentials_frame(user, password, account)
            del password, user
            def run():
                with tempfile.TemporaryDirectory(prefix='session-', dir=work) as session:
                    mode = '--qualify-auth' if a.qualify_auth else ('--private-stdin-status-file' if a.credentials_env else '--private-stdin')
                    command = [java, '-Duser.home=' + session, '-cp', cp, 'JForexPersistent', mode]
                    if a.credentials_env:
                        print('PRIVATE_SESSION_DIRECTORY', session, flush=True)
                    code = run_child(command, frame, session, env, lease_fd, quiet=a.credentials_env or a.qualify_auth,
                                     timeout=150 if a.qualify_auth else None)
                    if a.qualify_auth:
                        code = qualification_result(session, code)
                        print('AUTHENTICATED_DEMO_PASS' if code == 0 else 'AUTH_QUALIFICATION_HOLD', flush=True)
                    if a.credentials_env:
                        print('SDK_PROCESS_EXIT', code, flush=True)
                    return code
            previous = {sig: signal.signal(sig, stop_signal) for sig in (signal.SIGTERM, signal.SIGHUP)}
            try:
                with account_lease(account) as lease_fd:
                    return run() if a.qualify_auth else supervise(run)
            finally:
                for sig, handler in previous.items():
                    signal.signal(sig, handler)
    except LeaseBusy:
        print('R114F_ACCOUNT_LEASE_BUSY', file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, subprocess.SubprocessError, getpass.GetPassWarning):
        print('R114E_LAUNCH_BLOCKED', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())

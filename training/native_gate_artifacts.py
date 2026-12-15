"""Offline native gate command binding and byte evidence; not source authentication."""
import hashlib
import json
import math
import os
import stat
import xml.etree.ElementTree as ET
from pathlib import Path


# Exact CMake command suffixes for the eight reviewed tests.
COMMANDS = {
    'dynamic_native_ratio_component': ('training/dynamic_ratio_component_test.py', 'test_dynamic_ratio_dump'),
    'offline_corpus_qualification_contracts': ('training/offline_qualification_test.py', 'test_real_quote_parity_dump', 'test_real_h1_parity_dump', 'test_dynamic_ratio_dump'),
    'behavior_native_lifecycle': ('test_behavior_lifecycle',),
    'behavior_paired_quote_lifecycle': ('test_behavior_paired_replay',),
    'behavior_native_stream_replay': ('test_behavior_stream_replay',),
    'native_receipt_assembly_contracts': ('training/native_receipt_assembly_test.py',),
    'ctrader_native_diagnostic_contracts': ('training/ctrader_native_diagnostic_test.py', 'test_real_quote_parity_dump', 'test_real_h1_parity_dump', 'test_dynamic_ratio_dump'),
    'native_v2_multifill_review_contracts': ('training/multifill_replay_review_test.py', '--native-exe', 'test_behavior_stream_replay'),
}


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def command_inventory(raw, repo, build, python):
    repo, build = Path(repo).resolve(), Path(build).resolve()
    python = str(Path(python).resolve(strict=True))
    rows = json.loads(raw)['tests']
    result = {}
    for row in rows:
        name = row['name']
        if name not in COMMANDS:
            continue
        need(name not in result, 'duplicate gate test')
        spec = COMMANDS[name]
        expected = [python] if spec[0].startswith('training/') else []
        for arg in spec:
            expected.append(arg if arg.startswith('--') else str((repo if arg.startswith('training/') else build)/arg))
        cmd = row.get('command')
        need(type(cmd) is list and all(type(x) is str for x in cmd), 'missing command: '+name)
        if spec[0].startswith('training/') and cmd:
            cmd = [str(Path(cmd[0]).resolve(strict=True)), *cmd[1:]]
        need(cmd == expected, 'wrong gate command: '+name)
        props = {p['name']:p['value'] for p in row.get('properties', [])}
        need(not any(props.get(k) for k in ('DISABLED','WILL_FAIL','SKIP_RETURN_CODE','SKIP_REGULAR_EXPRESSION','PASS_REGULAR_EXPRESSION','FIXTURES_REQUIRED','FIXTURES_SETUP','FIXTURES_CLEANUP','ENVIRONMENT','ENVIRONMENT_MODIFICATION')), 'unsafe test properties: '+name)
        result[name] = expected
    need(set(result) == set(COMMANDS), 'missing gate commands')
    return result


def file_record(path):
    path = Path(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        before = os.fstat(f.fileno())
        need(stat.S_ISREG(before.st_mode), 'not regular artifact')
        h = hashlib.sha256()
        for data in iter(lambda: f.read(1024*1024), b''):
            h.update(data)
        after = os.fstat(f.fileno())
        need((before.st_size,before.st_mtime_ns,before.st_ctime_ns) == (after.st_size,after.st_mtime_ns,after.st_ctime_ns), 'artifact changed during read')
    return dict(bytes=after.st_size, sha256=h.hexdigest())


def artifact_inventory(commands, repo, build):
    repo, build = Path(repo).resolve(), Path(build).resolve()
    out = {}
    for name,spec in COMMANDS.items():
        need(name in commands, 'missing command')
        for arg in spec:
            if arg.startswith('--'):
                continue
            root, label = (repo,'source/') if arg.startswith('training/') else (build,'binary/')
            path = root/arg
            need(path.resolve(strict=True) == path, 'artifact symlink or path escape')
            if label == 'binary/':
                need(os.access(path, os.X_OK), 'binary not executable')
            out[label+arg] = file_record(path)
    return out


def strict_report(path):
    root = ET.parse(path).getroot()
    need(root.tag in ('testsuite','testsuites'), 'JUnit root')
    rows = root.findall('.//testcase')
    names = [x.get('name') for x in rows]
    need(len(names) == len(COMMANDS) and set(names) == set(COMMANDS), 'incorrect executed test inventory')
    for node in root.iter():
        if node.tag in ('testsuite','testsuites'):
            for k in ('failures','errors','skipped','disabled'):
                need(node.get(k,'0') == '0', 'JUnit nonzero '+k)
        need(node.tag not in ('failure','error','skipped'), 'JUnit failed or skipped')
    result = {}
    for x in rows:
        need(x.get('status') in (None,'run') and x.get('time') is not None, 'test did not run')
        duration = float(x.get('time'))
        need(math.isfinite(duration) and duration >= 0, 'invalid test duration')
        result[x.get('name')] = duration
    return result

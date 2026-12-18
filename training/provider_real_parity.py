"""7i: exact native M1 parity on a pinned diagnostic corpus; no training authority."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess
import tempfile

RECORD = struct.Struct('<QQdd')
BAR = struct.Struct('<Qdddd')


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def reference(source, sink, start, end, sessions, basis):
    need(source.read(8) == b'TBQSEQ01', 'magic')
    seq = last = index = count = 0
    current = None
    while True:
        raw = source.read(RECORD.size)
        if not raw:
            break
        need(len(raw) == RECORD.size, 'truncated record')
        i, t, b, a = RECORD.unpack(raw)
        minute = t // 60000
        need(i == seq + 1 and t > 0 and t >= last and start <= minute < end
             and math.isfinite(b) and math.isfinite(a) and 0 < b <= a, 'quote')
        while index < len(sessions) and sessions[index][1] <= minute:
            index += 1
        need(index < len(sessions) and sessions[index][0] <= minute, 'calendar')
        p = (b, a, b + (a - b) * .5)[basis]
        if current is None or current[0] != minute + 1:
            if current is not None:
                sink.write(BAR.pack(*current))
                count += 1
            current = [minute + 1, p, p, p, p]
        else:
            current[2] = max(current[2], p)
            current[3] = min(current[3], p)
            current[4] = p
        seq, last = i, t
    need(current is not None, 'empty stream')
    sink.write(BAR.pack(*current))
    return seq, count + 1


def run(report_path, calendar_path, stream, executable, output):
    report_path, calendar_path, stream, executable, output = map(
        Path, (report_path, calendar_path, stream, executable, output))
    report = json.loads(report_path.read_bytes())
    corpus, h1 = report['corpus'], report['h1']
    need(report['schema'] == 'TBPROVIDEROFFLINE01' and
         report['status'] == 'DIAGNOSTIC_STREAM_PASS_PROVENANCE_HOLD' and
         report['training_qualified'] is False and not report['blockers'] and
         corpus['schema'] == 'TBPROVIDERCORPUS01' and corpus['status'] == 'STRUCTURAL_PASS' and
         not corpus['blockers'] and h1['paired_h1'] >= 101 and h1['missing_h1'] == 0,
         'diagnostic report')
    cal = json.loads(calendar_path.read_bytes())
    canonical = json.dumps(cal, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    need(hashlib.sha256(canonical).hexdigest() == corpus['calendar_sha256'], 'calendar pin')
    start, end = corpus['start'], corpus['end']
    need(type(start) is int and type(end) is int and 0 < start < end <= (2**64-1)//60000
         and 120*1440 <= end-start <= 366*1440 and cal['start'] <= start < end <= cal['end'], 'window')
    sessions = cal['sessions']
    need(type(sessions) is list and 0 < len(sessions) <= 1000000, 'sessions')
    last = 0
    for a, b in sessions:
        need(type(a) is int and type(b) is int and last <= a < b <= (2**64-1)//60000, 'session')
        last = b
    pin = digest(stream)
    need(pin == corpus['stream']['stream_sha256'], 'stream pin')
    exe_pin = digest(executable)
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        schedule = tmp/'calendar.bin'
        with schedule.open('wb') as f:
            f.write(struct.pack('<QQQ', start, end, len(sessions)))
            for a, b in sessions:
                f.write(struct.pack('<QQ', a, b))
        for basis, name in enumerate(('bid', 'ask', 'midpoint')):
            ref, native = tmp/'reference.bin', tmp/'native.bin'
            with stream.open('rb') as src, ref.open('wb') as dst:
                quotes, bars = reference(src, dst, start, end, sessions, basis)
            need(quotes == corpus['stream']['count'] and bars == corpus['coverage']['observed_open_minutes'], 'counts')
            with stream.open('rb') as src, native.open('wb') as dst:
                subprocess.run([str(executable.resolve()), str(schedule), str(basis)], stdin=src, stdout=dst, check=True)
            with ref.open('rb') as a, native.open('rb') as b:
                while True:
                    x, y = a.read(1024*1024), b.read(1024*1024)
                    need(x == y, 'native byte mismatch: '+name)
                    if not x:
                        break
            rows.append(dict(basis=name, quotes=quotes, bars=bars, bars_sha256=digest(ref)))
    need(digest(stream) == pin and digest(executable) == exe_pin, 'input changed during run')
    result = dict(schema='TBREALM1PARITY01', provider=corpus['provider'], symbol=corpus['symbol'],
                  stream_sha256=pin, calendar_sha256=corpus['calendar_sha256'],
                  report_sha256=digest(report_path), executable_sha256=exe_pin, rows=rows,
                  status='M1_BINARY_PARITY_PASS', source_authenticated=False,
                  mathematical_ratio_parity_verified=False, training_qualified=False)
    with output.open('x') as f:
        json.dump(result, f, sort_keys=True)
        f.write('\n')
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('report', 'calendar', 'stream', 'executable', 'output'):
        p.add_argument('--'+key, type=Path, required=True)
    a = p.parse_args()
    run(a.report, a.calendar, a.stream, a.executable, a.output)
    return 2  # no training authority


if __name__ == '__main__':
    raise SystemExit(main())

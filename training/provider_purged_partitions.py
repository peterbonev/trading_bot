"""7h: diagnostic chronological partitions; never authorizes NN training."""
import argparse
import hashlib
import json
from pathlib import Path


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def partition(rows, start, end, train_end, calibration_end, embargo):
    """All times UTC epoch minutes; dependency intervals are half-open.

    Each sample declares its complete feature/label dependency interval,
    including warmup and the final outcome. No dependency may cross a split.
    """
    need(all(type(v) is int for v in (start, end, train_end, calibration_end, embargo))
         and 0 <= start < train_end < calibration_end < end and embargo >= 0,
         'partition policy')
    bounds = ((start, train_end), (train_end + embargo, calibration_end),
              (calibration_end + embargo, end))
    need(all(a < b for a, b in bounds), 'empty policy window')
    groups = {k: [] for k in ('train', 'calibration', 'test', 'purged')}
    previous = -1
    for row in rows:
        need(type(row) is dict and set(row) == {'decision', 'feature_start', 'label_end'},
             'sample schema')
        d, a, b = (row[k] for k in ('decision', 'feature_start', 'label_end'))
        need(all(type(v) is int for v in (d, a, b)) and
             start <= a <= d < b <= end and d > previous, 'sample interval/order')
        previous = d
        name = 'purged'
        for key, (lo, hi) in zip(('train', 'calibration', 'test'), bounds):
            if lo <= a and b <= hi:
                name = key
                break
        groups[name].append(row)
    need(all(groups[k] for k in ('train', 'calibration', 'test')), 'empty partition')
    return groups


def run(report_path, stream, manifest_path, manifest_sha256, output, train_end,
        calibration_end, embargo):
    report_raw = Path(report_path).read_bytes()
    report = json.loads(report_raw)
    need(report['schema'] == 'TBPROVIDEROFFLINE01' and
         report['status'] == 'DIAGNOSTIC_STREAM_PASS_PROVENANCE_HOLD' and
         not report['blockers'] and report['training_qualified'] is False,
         'diagnostic corpus required')
    corpus = report['corpus']
    h1 = report['h1']
    need(corpus['schema'] == 'TBPROVIDERCORPUS01' and
         corpus['status'] == 'STRUCTURAL_PASS' and not corpus['blockers'] and
         corpus['end'] - corpus['start'] >= 120 * 1440 and
         type(h1['paired_h1']) is int and h1['paired_h1'] >= 101 and
         h1['missing_h1'] == 0, 'coverage gate')
    stream_hash = digest(stream)
    need(stream_hash == corpus['stream']['stream_sha256'], 'stream digest')
    raw = Path(manifest_path).read_bytes()
    need(hashlib.sha256(raw).hexdigest() == manifest_sha256, 'manifest digest')
    m = json.loads(raw)
    need(type(m) is dict and set(m) == {'provider', 'symbol', 'stream_sha256',
         'start', 'end', 'samples'} and m['provider'] == corpus['provider'] and
         m['symbol'] == corpus['symbol'] and m['stream_sha256'] == stream_hash and
         m['start'] == corpus['start'] and m['end'] == corpus['end'] and
         type(m['samples']) is list, 'manifest scope')
    groups = partition(m['samples'], m['start'], m['end'], train_end,
                       calibration_end, embargo)
    result = dict(schema='TBPURGEDPARTITIONS01', provider=m['provider'],
                  symbol=m['symbol'], stream_sha256=stream_hash,
                  report_sha256=hashlib.sha256(report_raw).hexdigest(),
                  manifest_sha256=manifest_sha256, start=m['start'], end=m['end'],
                  train_end=train_end, calibration_end=calibration_end,
                  embargo=embargo, groups=groups,
                  status='DIAGNOSTIC_PARTITION_PASS',
                  sample_dependencies_verified=False, source_authenticated=False,
                  native_parity_verified=False, training_qualified=False)
    with Path(output).open('x', encoding='utf-8') as f:
        json.dump(result, f, sort_keys=True, separators=(',', ':'))
        f.write('\n')
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('report', 'stream', 'manifest', 'output'):
        p.add_argument('--' + key, type=Path, required=True)
    p.add_argument('--manifest-sha256', required=True)
    for key in ('train-end', 'calibration-end', 'embargo'):
        p.add_argument('--' + key, type=int, required=True)
    a = p.parse_args()
    run(a.report, a.stream, a.manifest, a.manifest_sha256, a.output,
        a.train_end, a.calibration_end, a.embargo)
    return 2  # diagnostic only


if __name__ == '__main__':
    raise SystemExit(main())

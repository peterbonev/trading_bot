#!/usr/bin/env python3
"""Offline native qualification: pinned checkouts, complete roster, two builds."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import xml.etree.ElementTree as ET

REQUIRED = set('''core_contracts indicator_contracts rolling_observation runtime_status
live_refused default_refused nn_router model_gate settlement_journal hierarchy simd_infer
shadow_bridge replay_builder portfolio_guard shadow_integration observed_shadow
indicator_r180_parity profit_ledger profit_registry profit_growth registry_shadow model_bank
mathematical_ratios ratio_wire ratio_backing ratio_native_node_recovery ratio_attached_lookup
ratio_native_profitable_membership mathematical_expert_bank atomic_trading_consultant
parallel_adaptive_observation continuous_position_consultation calendar_indicator_contracts
calendar_observation_contracts behavior_benchmark_contracts behavior_discrepancy_contracts
behavior_protection_contracts behavior_router_contracts behavior_replay_contracts
behavior_settlement_contracts behavior_router_native_arbitration calendar_experts_abi
calendar_position_abi behavior_calendar_router_contracts calendar_experts_python_parity
behavior_forecast_analogues behavior_native_lifecycle behavior_quote_replay_contracts
behavior_paired_quote_lifecycle quote_stream_contracts quote_stream_python_parity
behavior_native_stream_replay quote_entry_anchor_contracts native_replay_segment_contracts
provider_corpus_contracts quote_calendar_ratio_python_parity multi_provider_economic_contracts
venue_training_contracts paired_h1_contracts paired_h1_campaign_contracts h1_side_join_contracts
archive_receipt_review_contracts provider_corpus_offline_contracts provider_archive_inventory_contracts
provider_readiness_contracts provider_acquisition_remediation_contracts independent_native_h1_parity
offline_corpus_qualification_contracts dynamic_native_ratio_component native_receipt_assembly_contracts
ctrader_native_diagnostic_contracts native_v2_multifill_review_contracts retention_pin_authority_contracts
retained_native_multifill_authority_contracts retention_authority_ipc_contracts retention_anchor_contracts'''.split())
FORBIDDEN = {'calendar_expert_training_contracts', 'retention_monotonic_store_contracts'}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def roster(raw):
    names = [t['name'] for t in json.loads(raw)['tests']]
    require(len(names) == len(set(names)), 'duplicate registered tests')
    require(REQUIRED <= set(names), 'missing tests: ' + ', '.join(sorted(REQUIRED - set(names))))
    require(not FORBIDDEN.intersection(names), 'privileged or training test enabled')
    return names


def verify_results(path, names):
    root = ET.parse(path).getroot()
    cases = list(root.iter('testcase'))
    require(Counter(c.attrib['name'] for c in cases) == Counter(names), 'executed roster differs')
    for c in cases:
        require(c.get('status') == 'run' and not any(c.find(t) is not None
                for t in ('failure', 'error', 'skipped')), 'nonpassing test: ' + c.attrib['name'])
    return len(cases)


def verify_compile(path, sanitized):
    commands = json.loads(path.read_text())
    require(bool(commands), 'empty compile database')
    for entry in commands:
        args = entry.get('arguments') or shlex.split(entry['command'])
        if sanitized:
            require('-fsanitize=address,undefined' in args, 'missing sanitizer flags: ' + entry['file'])
        else:
            opts = [x for x in args if re.fullmatch(r'-O(?:[0-3sgz]|fast)?', x)]
            require(bool(opts) and opts[-1] in ('-O2', '-O3'), 'not optimized: ' + entry['file'])


def checkout(path, revision):
    require(re.fullmatch('[0-9a-f]{40}', revision), 'full lowercase commit SHA required')
    def git(*args):
        return subprocess.check_output(['git', '-C', str(path), *args], text=True).strip()
    require(Path(git('rev-parse', '--show-toplevel')).resolve() == path, 'not checkout root')
    require(git('rev-parse', 'HEAD') == revision, 'checkout revision mismatch: ' + str(path))
    require(not git('status', '--porcelain', '--untracked-files=all'), 'dirty checkout: ' + str(path))


def run(args, log, env):
    with log.open('wb') as f:
        p = subprocess.run(args, stdout=f, stderr=subprocess.STDOUT, env=env, check=False)
    require(p.returncode == 0, f'command failed ({p.returncode}): {log}')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'hyperroot', 'out'):
        p.add_argument('--' + name, type=Path, required=True)
    for name in ('revision', 'hyperroot-revision'):
        p.add_argument('--' + name, required=True)
    p.add_argument('--jobs', type=int, default=2)
    a = p.parse_args()
    source, hyperroot, out = (x.resolve() for x in (a.source, a.hyperroot, a.out))
    require(sys.platform.startswith('linux') and os.geteuid() != 0, 'use an unprivileged Linux account')
    require(a.jobs > 0, 'jobs must be positive')
    require(not any(out == x or x in out.parents for x in (source, hyperroot)), 'output must be outside checkouts')
    checkout(source, a.revision)
    checkout(hyperroot, a.hyperroot_revision)
    out.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', ASAN_OPTIONS='halt_on_error=1:detect_leaks=1',
               UBSAN_OPTIONS='halt_on_error=1:print_stacktrace=1')
    report = {'status': 'HOLD', 'trading_revision': a.revision, 'hyperroot_revision': a.hyperroot_revision,
              'required_count': len(REQUIRED), 'campaigns': {}, 'hardware_rollback': 'HOLD',
              'physical_ssd': 'HOLD', 'privileged_campaign': 'SEPARATE', 'training': 'HOLD', 'production': 'HOLD'}
    try:
        for mode, buildtype, sanitize in [('optimized', 'Release', 'OFF'), ('sanitized', 'Debug', 'ON')]:
            b = out / mode
            run(['cmake', '-S', str(source), '-B', str(b), '-DCMAKE_BUILD_TYPE=' + buildtype,
                 '-DBUILD_TESTING=ON', '-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',
                 '-DTB_BUILD_SHADOW=ON', '-DTB_SANITIZE=' + sanitize,
                 '-DTB_TEST_PRIVILEGED_AUTHORITY=OFF', '-DTB_TEST_TRAINING_PYTORCH=OFF',
                 '-DTB_HYPERROOT_DEV=' + str(hyperroot)], out / (mode + '.configure.log'), env)
            verify_compile(b / 'compile_commands.json', sanitize == 'ON')
            (out / (mode + '.compile_commands.json')).write_bytes((b / 'compile_commands.json').read_bytes())
            run(['cmake', '--build', str(b), '--parallel', str(a.jobs)], out / (mode + '.build.log'), env)
            listing = out / (mode + '.roster.json')
            run(['ctest', '--test-dir', str(b), '--show-only=json-v1'], listing, env)
            names = roster(listing.read_text())
            if mode == 'sanitized':
                require(set(names) == set(report['campaigns']['optimized']['tests']), 'build rosters differ')
            xml = out / (mode + '.junit.xml')
            run(['ctest', '--test-dir', str(b), '--no-tests=error', '--output-on-failure',
                 '--parallel', '1', '--output-junit', str(xml)], out / (mode + '.ctest.log'), env)
            count = verify_results(xml, names)
            checkout(source, a.revision)
            checkout(hyperroot, a.hyperroot_revision)
            report['campaigns'][mode] = {'status': 'PASS', 'count': count, 'tests': sorted(names)}
        report['status'] = 'NATIVE_NONPRIVILEGED_CAMPAIGN_PASS'
    except (RuntimeError, OSError, ValueError, KeyError, ET.ParseError, subprocess.SubprocessError) as e:
        report['error'] = str(e)
    finally:
        report['evidence_sha256'] = {f.name: hashlib.sha256(f.read_bytes()).hexdigest()
                                     for f in sorted(out.iterdir()) if f.is_file()}
        (out / 'report.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    print(report['status'])
    return 0 if report['status'] == 'NATIVE_NONPRIVILEGED_CAMPAIGN_PASS' else 1


if __name__ == '__main__':
    sys.exit(main())

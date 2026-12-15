"""Retain paired native gate direct evidence; never authorize trading or admission."""
import argparse
import io
import json
import os
import re
import stat
import sys
from pathlib import Path
from native_gate_artifacts import COMMANDS, command_inventory, strict_report
from retained_artifact_roster import Store, MAX, canonical, digest, ispin, need

MODES = ('release', 'sanitized')
FLAGS = ('real_data', 'source_authenticated', 'training_qualified', 'order_authorized', 'production_qualified')
EXTRA = {'command_metadata': 'native-execution-commands.json', 'junit': 'native-execution-gate.xml', 'cmake_cache': 'CMakeCache.txt'}
DIRECT = {('source/' if a.startswith('training/') else 'binary/')+a
          for spec in COMMANDS.values() for a in spec if not a.startswith('--')}
FIELDS = {'schema','revision','sanitized','tests','commands','artifacts','status',*FLAGS,*EXTRA}


def name(mode, key):
    return mode+'--'+key.replace('/', '--')


def read(path):
    path = Path(path)
    need(path.resolve(strict=True) == path, 'symlink or path escape')
    fd = os.open(path, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        a = os.fstat(f.fileno())
        need(stat.S_ISREG(a.st_mode) and a.st_size <= MAX, 'artifact type/size')
        raw = f.read(MAX+1); b = os.fstat(f.fileno())
    need(len(raw) == a.st_size and (a.st_size,a.st_mtime_ns,a.st_ctime_ns) ==
         (b.st_size,b.st_mtime_ns,b.st_ctime_ns), 'artifact changed')
    return raw


def check_bytes(raw, record):
    need(type(record) is dict and set(record) == {'bytes','sha256'} and
         type(record['bytes']) is int and record['bytes'] == len(raw) and
         record['sha256'] == digest(raw), 'artifact record mismatch')


def report(raw, trusted, revision, mode):
    need(ispin(trusted) and digest(raw) == trusted, 'independent report pin')
    r = json.loads(raw)
    need(type(r) is dict and set(r) == FIELDS and r['schema'] == 'TBNATIVEEXECGATE01' and
         type(revision) is str and re.fullmatch('[0-9a-f]{40}',revision) is not None and
         r['revision'] == revision and mode in MODES and r['sanitized'] is (mode=='sanitized') and
         r['status'] == 'SYNTHETIC_NATIVE_GATE_PASS' and all(r[k] is False for k in FLAGS), 'gate identity/flags')
    need(type(r['artifacts']) is dict and set(r['artifacts']) == DIRECT and
         type(r['commands']) is dict and set(r['commands']) == set(COMMANDS), 'gate inventory')
    return r


def verify_members(members, revision, trusted_reports):
    need(type(trusted_reports) is dict and set(trusted_reports)==set(MODES), 'report pins')
    expected = {name(m,k) for m in MODES for k in (*DIRECT,*EXTRA,'report')}
    need(type(members) is dict and set(members) == expected, 'incomplete pair')
    results = {}
    for mode in MODES:
        get = lambda k: members[name(mode,k)]
        r = report(get('report'),trusted_reports[mode],revision,mode)
        for k,rec in r['artifacts'].items(): check_bytes(get(k),rec)
        for k in EXTRA: check_bytes(get(k),r[k])
        need(strict_report(io.BytesIO(get('junit'))) == r['tests'], 'JUnit/report mismatch')
        results[mode] = r
    for k in DIRECT:
        if k.startswith('source/'):
            need(members[name('release',k)] == members[name('sanitized',k)], 'source mismatch across modes')
    return results


def collect(repo, builds, reports, revision, trusted_reports):
    repo = Path(repo).resolve(strict=True)
    need(type(builds) is dict and set(builds)==set(MODES) and type(reports) is dict and set(reports)==set(MODES), 'pair paths')
    builds = {m:Path(builds[m]).resolve(strict=True) for m in MODES}
    need(builds['release'] != builds['sanitized'] and all(not b.is_relative_to(repo) for b in builds.values()), 'distinct out-of-tree builds required')
    members = {}; total = 0
    def add(key, raw):
        nonlocal total
        total += len(raw); need(total <= MAX, 'pair budget')
        members[key] = raw
    for mode in MODES:
        b = builds[mode]
        raw = read(Path(reports[mode]).absolute()); r = report(raw,trusted_reports[mode],revision,mode)
        add(name(mode,'report'),raw)
        for k,rec in r['artifacts'].items():
            path = repo/k.removeprefix('source/') if k.startswith('source/') else b/k.removeprefix('binary/')
            raw = read(path); check_bytes(raw,rec); add(name(mode,k),raw)
        for k,p in EXTRA.items():
            raw = read(b/p); check_bytes(raw,r[k]); add(name(mode,k),raw)
        raw = members[name(mode,'command_metadata')]
        need(command_inventory(raw,repo,b,sys.executable) == r['commands'], 'command metadata mismatch')
    verify_members(members,revision,trusted_reports)
    roster = dict(schema='TBARTIFACTROSTER01', members=[dict(name=k,size=len(v),sha256=digest(v)) for k,v in sorted(members.items())])
    return roster,digest(canonical(roster)),members


def retain(store, roster, trusted_roster, members, revision, trusted_reports):
    verify_members(members,revision,trusted_reports)
    store.retain(roster,trusted_roster,members)
    return verify(store,trusted_roster,revision,trusted_reports)


def verify(store, trusted_roster, revision, trusted_reports):
    members = store.load(trusted_roster,durable=True)
    verify_members(members,revision,trusted_reports)
    return dict(schema='TBNATIVEGATERETAIN01',revision=revision,roster_sha256=trusted_roster,
                report_pins=trusted_reports,member_count=len(members),status='RETAINED_DIRECT_GATE_EVIDENCE_ONLY',
                real_data=False,source_authenticated=False,training_qualified=False,order_authorized=False,production_qualified=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('prepare','retain','verify')); p.add_argument('--revision',required=True)
    p.add_argument('--release-pin',required=True); p.add_argument('--sanitized-pin',required=True)
    p.add_argument('--repo'); p.add_argument('--release-build'); p.add_argument('--sanitized-build')
    p.add_argument('--release-report'); p.add_argument('--sanitized-report'); p.add_argument('--store'); p.add_argument('--roster-pin')
    a=p.parse_args(); pins=dict(release=a.release_pin,sanitized=a.sanitized_pin)
    if a.action != 'verify':
        need(all((a.repo,a.release_build,a.sanitized_build,a.release_report,a.sanitized_report)), 'collection paths required')
        roster,rp,members=collect(a.repo,dict(release=a.release_build,sanitized=a.sanitized_build),dict(release=a.release_report,sanitized=a.sanitized_report),a.revision,pins)
        if a.action=='prepare':
            print(json.dumps(dict(roster=roster,proposed_roster_sha256=rp,order_authorized=False,production_qualified=False),sort_keys=True));return
        need(rp==a.roster_pin,'independently reviewed roster pin required')
    need(a.store and ispin(a.roster_pin),'store and reviewed roster pin required')
    with Store(a.store) as store:
        result=retain(store,roster,a.roster_pin,members,a.revision,pins) if a.action=='retain' else verify(store,a.roster_pin,a.revision,pins)
    print(json.dumps(result,sort_keys=True))

if __name__=='__main__': main()

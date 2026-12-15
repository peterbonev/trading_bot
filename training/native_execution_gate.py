"""Fail-closed local native ratio/lifecycle qualification, synthetic fixtures only."""
import argparse, json, os, re, subprocess, sys, xml.etree.ElementTree as ET
from pathlib import Path
from native_gate_artifacts import command_inventory, artifact_inventory, strict_report, file_record

TARGETS=('test_dynamic_ratio_dump','test_real_quote_parity_dump','test_real_h1_parity_dump',
         'test_behavior_lifecycle','test_behavior_paired_replay','test_behavior_stream_replay')
TESTS=('dynamic_native_ratio_component','offline_corpus_qualification_contracts',
       'behavior_native_lifecycle','behavior_paired_quote_lifecycle','behavior_native_stream_replay',
       'native_receipt_assembly_contracts','ctrader_native_diagnostic_contracts',
       'native_v2_multifill_review_contracts')


def need(ok,msg):
    if not ok:raise ValueError(msg)


def capture(args):return subprocess.check_output(args,text=True).strip()


def revision(repo,expected):
    need(re.fullmatch('[0-9a-f]{40}',expected) is not None,'full reviewed commit required')
    need(capture(['git','-C',str(repo),'rev-parse','HEAD'])==expected,'unexpected checkout revision')
    need(not capture(['git','-C',str(repo),'status','--porcelain','--untracked-files=all']), 'checkout not clean')


def registered(raw):
    rows=json.loads(raw)['tests'];names=[x['name'] for x in rows]
    need(all(names.count(t)==1 for t in TESTS),'missing or duplicate required test')


def report(path):
    return strict_report(path)


def run(repo,build,expected,sanitize=False,jobs=2):
    repo,build=Path(repo).resolve(),Path(build).resolve()
    need(type(jobs) is int and 1<=jobs<=64,'jobs')
    need(not build.exists() and not build.is_relative_to(repo),'fresh out-of-tree build required')
    revision(repo,expected)
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
    if sanitize:
        env.update(ASAN_OPTIONS='detect_leaks=1:halt_on_error=1',UBSAN_OPTIONS='halt_on_error=1')
    subprocess.run(['cmake','-S',str(repo),'-B',str(build),'-DBUILD_TESTING=ON','-DTB_BUILD_SHADOW=ON',
                    '-DPython3_EXECUTABLE='+sys.executable,'-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',
                    '-DTB_SANITIZE='+('ON' if sanitize else 'OFF'),'-DCMAKE_BUILD_TYPE='+('Debug' if sanitize else 'Release')],check=True,env=env,stdout=sys.stderr)
    subprocess.run(['cmake','--build',str(build),'--parallel',str(jobs),'--target',*TARGETS],check=True,env=env,stdout=sys.stderr)
    base=['ctest','--test-dir',str(build)]
    raw=capture(base+['--show-only=json-v1']);registered(raw)
    commands=command_inventory(raw,repo,build,sys.executable)
    artifacts=artifact_inventory(commands,repo,build)
    metadata=build/'native-execution-commands.json';metadata.write_text(raw+'\n')
    junit=build/'native-execution-gate.xml'
    subprocess.run(base+['--output-on-failure','--output-junit',str(junit),'-R','^('+ '|'.join(TESTS)+')$'],check=True,env=env,stdout=sys.stderr)
    junit_record=file_record(junit);result=report(junit)
    need(junit_record==file_record(junit),'JUnit changed during review')
    need(commands==command_inventory(capture(base+['--show-only=json-v1']),repo,build,sys.executable),'test commands changed')
    need(artifacts==artifact_inventory(commands,repo,build),'test artifacts changed')
    revision(repo,expected)
    return dict(schema='TBNATIVEEXECGATE01',revision=expected,sanitized=sanitize,tests=result,
                commands=commands,artifacts=artifacts,command_metadata=file_record(metadata),junit=junit_record,
                cmake_cache=file_record(build/'CMakeCache.txt'),
                status='SYNTHETIC_NATIVE_GATE_PASS',real_data=False,source_authenticated=False,
                training_qualified=False,order_authorized=False,production_qualified=False)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo',type=Path,required=True);p.add_argument('--build',type=Path,required=True)
    p.add_argument('--expected-commit',required=True);p.add_argument('--sanitize',action='store_true');p.add_argument('--jobs',type=int,default=2)
    a=p.parse_args();print(json.dumps(run(a.repo,a.build,a.expected_commit,a.sanitize,a.jobs),sort_keys=True))

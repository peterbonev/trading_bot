"""Non-destructive local SSD qualification runner; never performs a power cut."""
import argparse,json,os,re,subprocess,sys,tempfile
from pathlib import Path
from demo_position_reconciliation import need

FAULT_TESTS=('execution_storage_fault_test','recovery_scale_test','publication_prepare_test',
             'durable_protection_journal_test','protection_checkpoint_migration_test',
             'active_protection_generation_test','protection_generation_integration_test',
             'native_receipt_execution_review_test','review_evidence_store_test',
             'multifill_execution_attribution_test','multifill_execution_integration_test',
             'multifill_replay_review_test','execution_retention_qualification_test',
             'execution_authority_restart_test','active_generation_authority_test',
             'journal_cost_integration_test')


def unescape(s):return re.sub(r'\\([0-7]{3})',lambda m:chr(int(m[1],8)),s)


def mount_for(root,text,device):
    root=Path(root);rows=[]
    for line in text.splitlines():
        a,sep,b=line.partition(' - ')
        if not sep:continue
        x,y=a.split(),b.split()
        if len(x)<6 or len(y)<2:continue
        p=Path(unescape(x[4]))
        if root.is_relative_to(p) and x[2]==device:rows.append((len(p.parts),p,y[0],y[1],x[2]))
    need(bool(rows),'mount not identified');rows.sort(reverse=True)
    _,mount,fs,source,dev=rows[0];return dict(mount=str(mount),filesystem=fs,source=unescape(source),device=dev)


def preflight(root,expected_device,sys_root=Path('/sys'),mountinfo=Path('/proc/self/mountinfo')):
    root=Path(root).resolve(strict=True);need(root.is_dir(),'existing test directory')
    dev=root.stat().st_dev;device=f'{os.major(dev)}:{os.minor(dev)}'
    need(device==expected_device,'reviewed block-device mismatch')
    result=mount_for(root,mountinfo.read_text(),device)
    need(result['filesystem'] in ('ext4','xfs'),'require ext4/xfs local block filesystem; overlay/tmpfs refused')
    block=(sys_root/'dev/block'/device).resolve(strict=True)
    need(not ('virtual' in block.parts or block.name.startswith(('loop','ram','dm-','md','vd','xvd'))),'virtual/aggregate block device refused')
    drive=block.parent if (block/'partition').exists() else block
    need((drive/'queue/rotational').read_text().strip()=='0','rotational or unidentified storage')
    return dict(result,root=str(root),block=block.name,drive=drive.name,nonrotational=True)


def run(root,expected_device,operator_reviewed,events=100000):
    need(operator_reviewed is True,'operator must independently review physical SSD and filesystem')
    need(type(events) is int and events>=100000,'full-scale minimum 100k')
    pre=preflight(root,expected_device);here=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix='tb-ssd-',dir=root) as work:
        env=dict(os.environ,TMPDIR=work,TEMP=work,TMP=work,PYTHONDONTWRITEBYTECODE='1')
        r=subprocess.run([sys.executable,'-B','-m','unittest','-v',*FAULT_TESTS],cwd=here,env=env,check=True,capture_output=True,text=True)
        raw=subprocess.check_output([sys.executable,'-B',str(here/'external_execution_head_bench.py'),'--events',str(events),'--root',work],env=env,text=True)
        result=json.loads(raw);need(result['events']==events and result['positions']==events//3 and result['production_qualified'] is False,'benchmark result')
        need(preflight(root,expected_device)==pre,'storage changed during run')
    return dict(schema='TBLOCALSSDQUAL01',status='FILESYSTEM_SOFTWARE_QUALIFIED_ONLY',device=pre,benchmark=result,
                software_fault_tests_passed=True,test_modules=list(FAULT_TESTS),test_log=r.stderr,physical_power_loss_qualified=False,
                storage_controller_failure_qualified=False,order_authorized=False,production_qualified=False)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True,type=Path);p.add_argument('--expected-device',required=True);p.add_argument('--operator-reviewed-ssd',action='store_true');p.add_argument('--events',type=int,default=100000);a=p.parse_args()
    print(json.dumps(run(a.root,a.expected_device,a.operator_reviewed_ssd,a.events),sort_keys=True))

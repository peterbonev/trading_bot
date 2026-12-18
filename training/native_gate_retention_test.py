"""Synthetic report and artifact fixtures; no actual native qualification."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from native_gate_artifacts import COMMANDS, command_inventory, file_record
from native_gate_retention import MODES, EXTRA, collect, retain, verify, name
from retained_artifact_roster import Store, canonical, digest

REV='a'*40


class Tests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.root=Path(d.name)
        self.repo=self.root/'repo';(self.repo/'training').mkdir(parents=True)
        self.store=self.root/'store';self.store.mkdir()
        self.builds={m:self.root/m for m in MODES};self.reports={m:self.root/(m+'.json') for m in MODES}
        self.pins={}
        for mode,b in self.builds.items():
            b.mkdir();rows=[];artifacts={}
            for n,spec in COMMANDS.items():
                cmd=[str(Path(sys.executable).resolve())] if spec[0].startswith('training/') else []
                for a in spec:
                    if a.startswith('--'):cmd.append(a);continue
                    source=a.startswith('training/');path=(self.repo if source else b)/a
                    path.write_bytes((a if source else mode+a).encode());path.chmod(0o700)
                    cmd.append(str(path));artifacts[('source/' if source else 'binary/')+a]=file_record(path)
                rows.append(dict(name=n,command=cmd,properties=[]))
            metadata=json.dumps(dict(tests=rows));(b/EXTRA['command_metadata']).write_text(metadata)
            (b/EXTRA['junit']).write_text('<testsuite>'+''.join(f'<testcase name="{n}" status="run" time="0.01"/>' for n in COMMANDS)+'</testsuite>')
            (b/EXTRA['cmake_cache']).write_text(mode)
            report=dict(schema='TBNATIVEEXECGATE01',revision=REV,sanitized=mode=='sanitized',tests={n:0.01 for n in COMMANDS},
                        commands=command_inventory(metadata,self.repo,b,sys.executable),artifacts=artifacts,status='SYNTHETIC_NATIVE_GATE_PASS',
                        real_data=False,source_authenticated=False,training_qualified=False,order_authorized=False,production_qualified=False,
                        **{k:file_record(b/v) for k,v in EXTRA.items()})
            self.write(mode,report)

    def write(self,mode,report):
        raw=canonical(report);self.reports[mode].write_bytes(raw);self.pins[mode]=digest(raw)

    def collect(self):return collect(self.repo,self.builds,self.reports,REV,self.pins)

    def test_pair_retention_fresh_process(self):
        roster,rp,members=self.collect();self.assertEqual(len(members),30)
        with Store(self.store) as s:
            self.assertEqual(retain(s,roster,rp,members,REV,self.pins)['member_count'],30)
            self.assertEqual(retain(s,roster,rp,members,REV,self.pins)['roster_sha256'],rp)
        shutil.rmtree(self.repo)
        for b in self.builds.values():shutil.rmtree(b)
        for p in self.reports.values():p.unlink()
        out=subprocess.check_output([sys.executable,'-B',str(Path(__file__).with_name('native_gate_retention.py')),'verify',
            '--revision',REV,'--release-pin',self.pins['release'],'--sanitized-pin',self.pins['sanitized'],
            '--store',str(self.store),'--roster-pin',rp],text=True)
        self.assertEqual(json.loads(out)['status'],'RETAINED_DIRECT_GATE_EVIDENCE_ONLY')
        self.assertIs(json.loads(out)['order_authorized'],False)

    def test_wrong_report_pin_and_revision(self):
        self.pins['release']='f'*64
        with self.assertRaises(ValueError):self.collect()
        r=json.loads(self.reports['release'].read_bytes());r['revision']='b'*40;self.write('release',r)
        with self.assertRaises(ValueError):self.collect()

    def test_mode_and_authorization_refused(self):
        r=json.loads(self.reports['sanitized'].read_bytes());r['sanitized']=False;self.write('sanitized',r)
        with self.assertRaises(ValueError):self.collect()
        r['sanitized']=True;r['order_authorized']=True;self.write('sanitized',r)
        with self.assertRaises(ValueError):self.collect()

    def test_binary_mutation(self):
        (self.builds['release']/'test_behavior_stream_replay').write_bytes(b'changed')
        with self.assertRaises(ValueError):self.collect()

    def test_junit_report_disagreement(self):
        r=json.loads(self.reports['release'].read_bytes());r['tests']['behavior_native_lifecycle']=2.0;self.write('release',r)
        with self.assertRaises(ValueError):self.collect()

    def test_command_metadata_disagreement(self):
        r=json.loads(self.reports['release'].read_bytes());r['commands']['behavior_native_lifecycle']=['/tmp/other'];self.write('release',r)
        with self.assertRaises(ValueError):self.collect()

    def test_missing_corrupt_or_unreviewed_roster(self):
        roster,rp,members=self.collect()
        with Store(self.store) as s:
            with self.assertRaises(ValueError):retain(s,roster,'f'*64,members,REV,self.pins)
            retain(s,roster,rp,members,REV,self.pins)
            p=self.store/(digest(members[name('release','report')])+'.bin');raw=p.read_bytes();p.unlink()
            with self.assertRaises(FileNotFoundError):verify(s,rp,REV,self.pins)
            p.write_bytes(raw+b'x')
            with self.assertRaises(ValueError):verify(s,rp,REV,self.pins)

if __name__=='__main__':unittest.main()

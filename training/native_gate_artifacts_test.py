import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from native_gate_artifacts import COMMANDS, command_inventory, artifact_inventory, strict_report, file_record


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.repo = Path(d.name)/'repo'; self.build = Path(d.name)/'build'
        self.repo.mkdir(); self.build.mkdir(); (self.repo/'training').mkdir()
        self.python = str(Path(sys.executable).resolve())
        self.rows = []
        for name,spec in COMMANDS.items():
            cmd = [self.python] if spec[0].startswith('training/') else []
            for arg in spec:
                if arg.startswith('--'): cmd.append(arg); continue
                path = (self.repo if arg.startswith('training/') else self.build)/arg
                path.write_bytes(b'fixture'); path.chmod(0o700); cmd.append(str(path))
            self.rows.append(dict(name=name,command=cmd,properties=[]))

    def inventory(self):
        return command_inventory(json.dumps(dict(tests=self.rows)),self.repo,self.build,self.python)

    def test_exact_inventory_and_mutation(self):
        cmds=self.inventory(); before=artifact_inventory(cmds,self.repo,self.build)
        self.assertEqual(len(before),11)
        (self.build/'test_dynamic_ratio_dump').write_bytes(b'changed')
        self.assertNotEqual(before,artifact_inventory(cmds,self.repo,self.build))

    def test_bad_commands_and_disabled(self):
        original=self.rows[0]['command'][:]
        for cmd in (original[:-1],original+['extra'],[self.python,'/tmp/substitute.py',original[-1]]):
            self.rows[0]['command']=cmd
            with self.assertRaises(ValueError): self.inventory()
        self.rows[0]['command']=original
        for key in ('DISABLED','WILL_FAIL','PASS_REGULAR_EXPRESSION','SKIP_RETURN_CODE','ENVIRONMENT'):
            self.rows[0]['properties']=[dict(name=key,value=True)]
            with self.assertRaises(ValueError): self.inventory()

    def test_duplicate_and_missing(self):
        row=self.rows.pop()
        with self.assertRaises(ValueError): self.inventory()
        self.rows.extend([row,row])
        with self.assertRaises(ValueError): self.inventory()

    def test_symlink_and_nonexecutable(self):
        cmds=self.inventory(); p=self.build/'test_dynamic_ratio_dump'
        p.chmod(0o600)
        with self.assertRaises(ValueError): artifact_inventory(cmds,self.repo,self.build)
        p.unlink(); p.symlink_to(self.build/'test_real_quote_parity_dump')
        with self.assertRaises(ValueError): artifact_inventory(cmds,self.repo,self.build)
        with self.assertRaises(OSError): file_record(p)

    def test_reports(self):
        p=self.build/'junit.xml'
        cases=[f'<testcase name="{n}" status="run" time="0.01"/>' for n in COMMANDS]
        def write(rows,attrs=''):
            p.write_text('<testsuite '+attrs+'>'+''.join(rows)+'</testsuite>')
        write(cases); self.assertEqual(len(strict_report(p)),8)
        for invalid in ('NaN','inf','-1'):
            write(cases[:-1]+[cases[-1].replace('0.01',invalid)])
            with self.assertRaises(ValueError): strict_report(p)
        for attr in ('failures="1"','skipped="1"','errors="1"'):
            write(cases,attr)
            with self.assertRaises(ValueError): strict_report(p)
        write(cases[:-1]+[cases[-1].replace('/>','><skipped/></testcase>')])
        with self.assertRaises(ValueError): strict_report(p)

    @unittest.skipUnless(shutil.which('cmake') and shutil.which('ctest') and shutil.which('cc'),'CMake toolchain required')
    def test_real_ctest_metadata_shape(self):
        # Tool integration only: dummy C and Python commands, never project qualification.
        targets=sorted({a for s in COMMANDS.values() for a in s if a.startswith('test_')})
        (self.repo/'dummy.c').write_text('int main(void){return 0;}\n')
        lines=['cmake_minimum_required(VERSION 3.16)','project(evidence_fixture C)','enable_testing()']
        for t in targets: lines.append(f'add_executable({t} dummy.c)')
        for name,spec in COMMANDS.items():
            args=[]
            if spec[0].startswith('training/'):
                args.append(f'"{self.python}"'); (self.repo/spec[0]).write_text('pass\n')
            for a in spec:
                args.append('"${CMAKE_CURRENT_SOURCE_DIR}/'+a+'"' if a.startswith('training/') else a if a.startswith('--') else '$<TARGET_FILE:'+a+'>')
            lines.append('add_test(NAME '+name+' COMMAND '+' '.join(args)+')')
        (self.repo/'CMakeLists.txt').write_text('\n'.join(lines)+'\n')
        subprocess.run(['cmake','-S',str(self.repo),'-B',str(self.build)],check=True,capture_output=True)
        subprocess.run(['cmake','--build',str(self.build),'--parallel','2'],check=True,capture_output=True)
        base=['ctest','--test-dir',str(self.build)]
        raw=subprocess.check_output(base+['--show-only=json-v1'],text=True)
        cmds=command_inventory(raw,self.repo,self.build,self.python)
        before=artifact_inventory(cmds,self.repo,self.build)
        out=self.build/'report.xml'
        subprocess.run(base+['--output-junit',str(out)],check=True,capture_output=True)
        self.assertEqual(len(strict_report(out)),8)
        self.assertEqual(before,artifact_inventory(cmds,self.repo,self.build))

if __name__=='__main__': unittest.main()

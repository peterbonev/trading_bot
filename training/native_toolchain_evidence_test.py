import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from native_gate_artifacts import COMMANDS,file_record
from native_toolchain_evidence import TARGETS,inspect,compilation_inventory,elf_evidence
import hashlib


@unittest.skipUnless(all(shutil.which(x) for x in ('cmake','gcc','readelf')),'GNU Linux toolchain required')
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d=tempfile.TemporaryDirectory();cls.addClassCleanup(d.cleanup);cls.root=Path(d.name)
        cls.repo=cls.root/'src';cls.repo.mkdir()
        (cls.repo/'fixture.c').write_text('int main(int argc,char **argv){volatile int a[4]={1,2,3,4};return a[argc]+(int)argv[0][0]+argc-1;}\n')
        lines=['cmake_minimum_required(VERSION 3.16)','project(fixture C)','option(TB_SANITIZE "sanitizers" OFF)',
               'if(TB_SANITIZE)','add_compile_options(-fsanitize=address,undefined -fno-omit-frame-pointer -fno-pie)',
               'add_link_options(-fsanitize=address,undefined -no-pie)','endif()']
        lines += ['add_executable('+t+' fixture.c)' for t in TARGETS]
        (cls.repo/'CMakeLists.txt').write_text('\n'.join(lines)+'\n')
        cls.builds={};cls.reports={};cls.pins={}
        for mode in (False,True):
            b=cls.root/('sanitized' if mode else 'release');cls.builds[mode]=b
            subprocess.run(['cmake','-S',str(cls.repo),'-B',str(b),'-DCMAKE_C_COMPILER='+shutil.which('gcc'),'-DCMAKE_EXPORT_COMPILE_COMMANDS=ON','-DTB_SANITIZE='+('ON' if mode else 'OFF'),'-DCMAKE_BUILD_TYPE='+('Debug' if mode else 'Release')],check=True,capture_output=True)
            subprocess.run(['cmake','--build',str(b),'--parallel','2'],check=True,capture_output=True)
            r=dict(schema='TBNATIVEEXECGATE01',revision='a'*40,sanitized=mode,status='SYNTHETIC_NATIVE_GATE_PASS',tests={n:0.01 for n in COMMANDS},cmake_cache=file_record(b/'CMakeCache.txt'),artifacts={'binary/'+t:file_record(b/t) for t in TARGETS},real_data=False,source_authenticated=False,training_qualified=False,order_authorized=False,production_qualified=False)
            p=cls.root/(b.name+'.json');p.write_text(json.dumps(r));cls.reports[mode]=p;cls.pins[mode]=hashlib.sha256(p.read_bytes()).hexdigest()

    def review(self,mode):return inspect(self.repo,self.builds[mode],self.reports[mode],self.pins[mode],shutil.which('readelf'))

    def test_release_and_sanitized_elf(self):
        for mode in (False,True):
            result=self.review(mode);self.assertEqual(len(result['binaries']),6);self.assertEqual(len(result['configured_compilations']),6)
            self.assertIs(result['order_authorized'],False)
            self.assertTrue(all(bool(x['sanitizer_imports'])==mode for x in result['binaries'].values()))

    def test_wrong_mode_and_runtime_link_only(self):
        with self.assertRaises(ValueError):elf_evidence(self.builds[False]/TARGETS[0],True,shutil.which('readelf'))
        with self.assertRaises(ValueError):elf_evidence(self.builds[True]/TARGETS[0],False,shutil.which('readelf'))
        p=self.root/'linkonly';src=self.root/'linkonly.c';src.write_text('int main(void){return 0;}\n')
        subprocess.run(['gcc',str(src),'-Wl,--no-as-needed','-lasan','-lubsan','-o',str(p)],check=True,capture_output=True)
        with self.assertRaises(ValueError):elf_evidence(p,True,shutil.which('readelf'))

    def test_compile_flag_removal_and_disable(self):
        b=self.builds[True];raw=(b/'compile_commands.json').read_text();rows=json.loads(raw);compiler=Path(shutil.which('gcc')).resolve()
        for cmd in (rows[0]['command'].replace('-fsanitize=address,undefined',''),rows[0]['command']+' -fno-sanitize=undefined',rows[0]['command']+' @opaque'):
            mutated=[dict(rows[0],command=cmd),*rows[1:]]
            with self.assertRaises(ValueError):compilation_inventory(json.dumps(mutated),self.repo,b,compiler,True)

    def test_gate_pin_and_binary_mutation(self):
        with self.assertRaises(ValueError):inspect(self.repo,self.builds[True],self.reports[True],'f'*64,shutil.which('readelf'))
        b=self.builds[False];p=b/TARGETS[0];old=p.read_bytes()
        try:
            p.write_bytes(old+b'changed')
            with self.assertRaises(ValueError):self.review(False)
        finally:p.write_bytes(old)

if __name__=='__main__':unittest.main()

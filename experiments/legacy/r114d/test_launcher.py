import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from run_persistent import PINNED, jar_inventory, clean_env, java_tools, compile_sources, resolve


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.deps = self.root / 'deps'; self.deps.mkdir()
        for name in PINNED:
            with zipfile.ZipFile(self.deps / name, 'w') as z: z.writestr('fixture', 'not an SDK')
    def tearDown(self): self.tmp.cleanup()
    def test_inventory(self): self.assertEqual(len(jar_inventory(self.deps)), 2)
    def test_official_source_classifier_excluded(self):
        with zipfile.ZipFile(self.deps / 'JForex-API-2.13.99-sources.jar', 'w') as z:
            z.writestr('fixture.java', 'source only')
        self.assertEqual(len(jar_inventory(self.deps)), 2)
    def test_other_version_sources_rejected(self):
        (self.deps / 'JForex-API-2.13.98-sources.jar').touch()
        with self.assertRaises(ValueError): jar_inventory(self.deps)
    def test_ipv6_opt_in(self):
        with patch.dict(os.environ, {'JAVA_TOOL_OPTIONS':'-Xmx256m', 'MAVEN_OPTS':'-Xmx512m'}, clear=True):
            env = clean_env(True)
            self.assertIn('-Xmx256m', env['JAVA_TOOL_OPTIONS'])
            self.assertIn('-Xmx512m', env['MAVEN_OPTS'])
            for k in ('JAVA_TOOL_OPTIONS', 'MAVEN_OPTS'):
                self.assertIn('-Djava.net.preferIPv6Addresses=true', env[k])
                self.assertIn('-Djava.net.preferIPv4Stack=false', env[k])
            self.assertEqual(clean_env()['JAVA_TOOL_OPTIONS'], '-Xmx256m')
    def test_missing(self):
        (self.deps / PINNED[0]).unlink()
        with self.assertRaises(ValueError): jar_inventory(self.deps)
    def test_mixed(self):
        (self.deps / 'JForex-API-0.jar').touch()
        with self.assertRaises(ValueError): jar_inventory(self.deps)
    def test_corruption(self):
        (self.deps / PINNED[0]).write_text('not zip')
        with self.assertRaises(ValueError): jar_inventory(self.deps)
    def test_env(self):
        with patch.dict(os.environ, {'DUKASCOPY_DEMO_PASSWORD':'fixture', 'JAVA_HOME':'fixture'}):
            self.assertNotIn('DUKASCOPY_DEMO_PASSWORD', clean_env())
            self.assertEqual(clean_env()['JAVA_HOME'], 'fixture')
    def test_tools(self):
        with patch.dict(os.environ, {'JAVA_HOME': '/nonexistent/fixture'}):
            with self.assertRaises(ValueError): java_tools()
    def test_compile_command(self):
        work = self.root / 'work'; work.mkdir()
        def fake_run(cmd, **kwargs):
            self.assertIn('--release', cmd); self.assertIn('17', cmd)
            self.assertEqual(kwargs['timeout'], 300)
            self.assertIn(str(work / 'runtime'), cmd[cmd.index('-cp')+1])
            (work / 'classes' / 'JForexPersistent.class').touch()
        with patch('run_persistent.subprocess.run', side_effect=fake_run):
            cp = compile_sources(self.root, work, self.deps, 'javac', {})
        self.assertIn(str(work / 'classes'), cp)
    def test_pom_copy(self):
        sdk=self.root/'original';sdk.mkdir();work=self.root/'work';work.mkdir()
        old='http://www.dukascopy.com/client/jforexlib/publicrepo'
        (sdk/'pom.xml').write_text(old)
        with patch('run_persistent.shutil.which', return_value='mvn'), patch('run_persistent.subprocess.run'):
            resolve(sdk, work, {})
        self.assertEqual((sdk/'pom.xml').read_text(),old)
        self.assertEqual((work/'sdk'/'pom.xml').read_text(),old.replace('http:', 'https:'))


if __name__ == '__main__': unittest.main()

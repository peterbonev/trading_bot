#!/usr/bin/env python3
"""Compile the account adapter using the two pinned official vendor jars. Not a runtime build."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://www.dukascopy.com/client/jforexlib/publicrepo/'
ARTIFACTS = {
    'com/dukascopy/api/JForex-API/2.13.99/JForex-API-2.13.99.jar': 'bad5923eb37b07aaf3f8f257eec1cfec57d645c1f61ea68ec2b7e179d3736ac2',
    'com/dukascopy/dds2/DDS2-jClient-JForex/3.6.51/DDS2-jClient-JForex-3.6.51.jar': 'daf2d98cded0a8ff85276965f0c10eb01692acff7949a5898ab295708e2c26c2',
}
SOURCES = ('r114b/SessionCore.java', 'r114c/SessionDriver.java', 'r114c/JForexPersistent.java', 'r114e/RecoveryPolicy.java')

def main():
    os.umask(0o077)
    env = {k: v for k, v in os.environ.items() if not k.startswith('DUKASCOPY_')}
    javac = str(Path(env['JAVA_HOME']) / 'bin/javac') if env.get('JAVA_HOME') else 'javac'
    with tempfile.TemporaryDirectory(prefix='r114-native-') as name:
        work = Path(name)
        jars = []
        for path, digest in ARTIFACTS.items():
            target = work / Path(path).name
            subprocess.run(['curl', '--fail', '--silent', '--show-error', '--location', '--proto', '=https', '--proto-redir', '=https', '--connect-timeout', '10', '--max-time', '90', '--output', str(target), BASE + path], check=True, env=env)
            if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                raise ValueError('pinned vendor JAR digest mismatch: ' + target.name)
            jars.append(str(target))
        classes = work / 'classes'; classes.mkdir()
        subprocess.run([javac, '--release', '17', '-cp', os.pathsep.join(jars), '-d', str(classes), *[str(ROOT / s) for s in SOURCES]], check=True, env=env, timeout=120)
        if not (classes / 'JForexPersistent.class').is_file(): raise ValueError('compiled class missing')
        print('NATIVE_API_COMPILE_PASS (not full runtime or authentication)')

if __name__ == '__main__': main()

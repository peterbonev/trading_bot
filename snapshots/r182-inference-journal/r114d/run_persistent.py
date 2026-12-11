#!/usr/bin/env python3
"""Compile R114C against the operator's official SDK; run only on a private TTY."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

SOURCES = ('r114b/SessionCore.java', 'r114c/SessionDriver.java', 'r114c/JForexPersistent.java', 'r114e/RecoveryPolicy.java')
SDK_SOURCE_JAR = 'JForex-API-2.13.99-sources.jar'
PINNED = ('JForex-API-2.13.99.jar', 'DDS2-jClient-JForex-3.6.51.jar')
HTTP_REPO = 'http://www.dukascopy.com/client/jforexlib/publicrepo'
HTTPS_REPO = 'https://www.dukascopy.com/client/jforexlib/publicrepo'


def clean_env(prefer_ipv6=False):
    env = {k: v for k, v in os.environ.items() if not k.startswith('DUKASCOPY_')}
    if prefer_ipv6:
        options = '-Djava.net.preferIPv4Stack=false -Djava.net.preferIPv6Addresses=true'
        for key in ('JAVA_TOOL_OPTIONS', 'MAVEN_OPTS'):
            env[key] = (env.get(key, '') + ' ' + options).strip()
    return env


def java_tools():
    home = os.environ.get('JAVA_HOME')
    tools = tuple(str(Path(home) / 'bin' / n) if home else shutil.which(n) for n in ('java', 'javac'))
    if not all(p and os.access(p, os.X_OK) for p in tools):
        raise ValueError('set JAVA_HOME to an installed JDK 17 or newer')
    return tools


def resolve(sdk, work, env):
    mvn = shutil.which('mvn')
    if not mvn or not (sdk / 'pom.xml').is_file():
        raise ValueError('Maven and official SDK pom.xml required')
    project = work / 'sdk'
    shutil.copytree(sdk, project, ignore=shutil.ignore_patterns('target', '.git'))
    pom = project / 'pom.xml'
    pom.write_text(pom.read_text().replace(HTTP_REPO, HTTPS_REPO))
    deps = work / 'deps'
    subprocess.run([mvn, '-B', '-q', 'org.apache.maven.plugins:maven-dependency-plugin:3.6.1:copy-dependencies', '-DincludeScope=runtime',
                    '-DoutputDirectory=' + str(deps)], cwd=project, env=env, check=True, timeout=1200)
    return deps


def jar_inventory(deps):
    jars = sorted(p for p in deps.glob('*.jar') if p.name != SDK_SOURCE_JAR)
    names = {p.name for p in jars}
    if not set(PINNED) <= names:
        raise ValueError('required SDK 3.6.51 and API 2.13.99 jars missing')
    if {n for n in names if n.startswith(('JForex-API-', 'DDS2-jClient-JForex-'))} != set(PINNED):
        raise ValueError('mixed JForex versions')
    for p in jars:
        if not p.is_file() or not zipfile.is_zipfile(p):
            raise ValueError('invalid jar')
    return jars


def sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def compile_sources(repo, work, deps, javac, env):
    jars = jar_inventory(deps)
    # Copy the dependency set into the private build to avoid subsequent path changes.
    frozen = work / 'runtime'
    frozen.mkdir(mode=0o700)
    for p in jars:
        shutil.copyfile(p, frozen / p.name)
    jars = jar_inventory(frozen)
    classes = work / 'classes'
    classes.mkdir(mode=0o700)
    source_paths = [repo / n for n in SOURCES]
    cp = os.pathsep.join(str(p) for p in jars)
    subprocess.run([javac, '--release', '17', '-encoding', 'UTF-8', '-cp', cp,
                    '-d', str(classes), *map(str, source_paths)], cwd=work, env=env, check=True, timeout=300)
    if not (classes / 'JForexPersistent.class').is_file():
        raise ValueError('expected entry point missing')
    for p in jars:
        print('DEPENDENCY_SHA256', p.name, sha256(p))
    print('SDK_CLASSPATH_COMPILE_PASS', flush=True)
    return os.pathsep.join([str(classes), cp])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument('--sdk', type=Path, help='official extracted SDK Maven project')
    source.add_argument('--deps', type=Path, help='trusted resolved SDK runtime jar directory')
    p.add_argument('--compile-only', action='store_true')
    p.add_argument('--prefer-ipv6', action='store_true', help='prefer IPv6 for JVM networking on IPv6-capable hosts')
    a = p.parse_args(argv)
    if os.name != 'posix': p.error('Linux/POSIX required')
    if not a.compile_only and not all(s.isatty() for s in (sys.stdin, sys.stdout, sys.stderr)):
        p.error('run from a private interactive TTY; do not capture raw account output')
    os.umask(0o077)
    env = clean_env(a.prefer_ipv6)
    repo = Path(__file__).resolve().parents[1]
    try:
        java, javac = java_tools()
        with tempfile.TemporaryDirectory(prefix='jforex-r114d-') as tmp:
            work = Path(tmp)
            deps = a.deps.resolve() if a.deps else resolve(a.sdk.resolve(), work, env)
            cp = compile_sources(repo, work, deps, javac, env)
            if a.compile_only: return 0
            home = work / 'home'
            home.mkdir(mode=0o700)
            if os.environ.get('DUKASCOPY_DEMO_ACCOUNT_ID'):
                env['DUKASCOPY_DEMO_ACCOUNT_ID'] = os.environ['DUKASCOPY_DEMO_ACCOUNT_ID']
            # No wall-clock session deadline. The Java driver owns attempt-specific deadlines.
            return subprocess.run([java, '-Duser.home=' + str(home), '-cp', cp, 'JForexPersistent'],
                                  cwd=work, env=env).returncode
    except (OSError, ValueError, subprocess.SubprocessError):
        print('R114D_LAUNCH_BLOCKED; inspect local build diagnostics privately', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())

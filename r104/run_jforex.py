#!/usr/bin/env python3
"""Compile the existing JForex demo probe in a private copy of the official SDK."""
import argparse
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import tempfile

HOST = 'platform.dukascopy.com'
SOURCES = ('r101/DemoSession.java', 'r94/DukascopyHistory.java', 'r104/JForexProbe.java')


def require_endpoint():
    with socket.create_connection((HOST, 443), timeout=10) as conn:
        with ssl.create_default_context().wrap_socket(conn, server_hostname=HOST):
            pass


def build(sdk, repo, work, maven):
    env = {k: v for k, v in os.environ.items() if not k.startswith('DUKASCOPY_')}
    project = work / 'sdk'
    shutil.copytree(sdk, project, ignore=shutil.ignore_patterns('target', '.git'))
    base = [maven, '-B', '-q', '-Dstyle.color=never']
    def evaluate(expression):
        raw = subprocess.check_output(base + ['help:evaluate', '-DforceStdout', '-Dexpression='+expression], cwd=project, env=env, timeout=180, text=True)
        path = Path(raw.strip()).resolve()
        if not path.is_relative_to(project.resolve()):
            raise ValueError('SDK build path escapes private project')
        return path
    source = evaluate('project.build.sourceDirectory')
    classes = evaluate('project.build.outputDirectory')
    source.mkdir(parents=True, exist_ok=True)
    for name in SOURCES:
        with (source / Path(name).name).open('xb') as f:
            f.write((repo / name).read_bytes())
    deps = work / 'dependencies'
    subprocess.run(base + ['compile', 'dependency:copy-dependencies', '-DincludeScope=runtime', '-DoutputDirectory='+str(deps)], cwd=project, env=env, check=True, timeout=1200)
    if not (classes / 'JForexProbe.class').is_file():
        raise ValueError('expected compiled probe missing')
    return classes, deps, project


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    p.add_argument('--sdk', type=Path, required=True, help='Extracted official SDK Maven project directory containing pom.xml')
    p.add_argument('--output', type=Path, help='New directory under an existing private parent')
    p.add_argument('--compile-only', action='store_true')
    a = p.parse_args()
    if os.name != 'posix': p.error('existing R94 exporter requires POSIX filesystem semantics')
    os.umask(0o077)
    sdk, repo = a.sdk.resolve(), a.repo.resolve()
    if not (sdk / 'pom.xml').is_file(): p.error('SDK pom.xml not found')
    if not all((repo / name).is_file() for name in SOURCES): p.error('required R101/R94/R104 sources not found')
    maven, java = shutil.which('mvn'), shutil.which('java')
    if not maven or not java: p.error('install Java JDK and Maven first')
    if not a.compile_only:
        if a.output is None: p.error('--output required for actual broker test')
        out = a.output.absolute()
        if out.exists() or out.is_symlink() or not out.parent.is_dir(): p.error('output must be new; parent must exist')
        if out.parent.stat().st_mode & 0o077: p.error('output parent must be private (mode 0700)')
        try: require_endpoint()
        except OSError:
            print('JFOREX_BOOTSTRAP_UNREACHABLE; no credentials used')
            return 2
    try:
        with tempfile.TemporaryDirectory(prefix='jforex-r104-') as tmp:
            classes, deps, project = build(sdk, repo, Path(tmp), maven)
            print('OFFICIAL_SDK_PROJECT_COMPILE_PASS', flush=True)
            if a.compile_only: return 0
            cp = os.pathsep.join((str(classes), str(deps / '*')))
            return subprocess.run([java, '-cp', cp, 'JForexProbe', str(out)], cwd=project, timeout=300).returncode
    except (OSError, ValueError, subprocess.SubprocessError):
        print('JFOREX_LAUNCH_BLOCKED; inspect local SDK/build/network diagnostics privately')
        return 2


if __name__ == '__main__':
    raise SystemExit(main())

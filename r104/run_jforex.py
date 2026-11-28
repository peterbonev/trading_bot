#!/usr/bin/env python3
"""Compile the existing JForex demo probe in a private copy of the official SDK."""
import argparse
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile
from urllib.request import Request, urlopen

HOST = 'platform.dukascopy.com'
DEMO_ENDPOINT = 'https://' + HOST + '/demo_3/jforex_3.jnlp'
SOURCES = ('r101/DemoSession.java', 'r94/DukascopyHistory.java', 'r104/JForexProbe.java')


def require_endpoint():
    # Use the runtime's configured HTTPS proxy when present. urllib retains
    # normal certificate and hostname validation for the fixed broker URL.
    req = Request(DEMO_ENDPOINT, method='HEAD')
    with urlopen(req, timeout=10, context=ssl.create_default_context()) as response:
        if response.status < 200 or response.status >= 400:
            raise OSError('unexpected broker bootstrap HTTP status')


def build(sdk, repo, work, maven, java):
    env = {k: v for k, v in os.environ.items() if not k.startswith('DUKASCOPY_')}
    project = work / 'sdk'
    shutil.copytree(sdk, project, ignore=shutil.ignore_patterns('target', '.git'))
    base = [maven, '-B', '-q', '-Dstyle.color=never']
    deps = work / 'dependencies'
    subprocess.run(base + ['dependency:copy-dependencies', '-DincludeScope=runtime', '-DoutputDirectory='+str(deps)], cwd=project, env=env, check=True, timeout=1200)
    jars = sorted(deps.glob('*.jar'))
    if not jars:
        raise ValueError('official SDK dependency jars missing')
    classes = work / 'classes'
    classes.mkdir(mode=0o700)
    log_config = work / 'log4j.properties'
    log_config.write_text(
        'log4j.rootLogger=WARN, console\n'
        'log4j.appender.console=org.apache.log4j.ConsoleAppender\n'
        'log4j.appender.console.Threshold=WARN\n'
        'log4j.appender.console.layout=org.apache.log4j.PatternLayout\n'
        'log4j.appender.console.layout.ConversionPattern=%d{ISO8601} %-5p %c{1} - %m%n\n'
    )
    compiler = shutil.which('javac')
    command = [compiler] if compiler else [java, '-m', 'jdk.compiler/com.sun.tools.javac.Main']
    command += ['-source', '8', '-target', '8', '-encoding', 'UTF-8', '-d', str(classes), '-classpath', os.pathsep.join(map(str, jars))]
    command += [str(repo / name) for name in SOURCES]
    subprocess.run(command, cwd=project, env=env, check=True, timeout=300)
    if not (classes / 'JForexProbe.class').is_file():
        raise ValueError('expected compiled probe missing')
    return classes, deps, project, log_config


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
            classes, deps, project, log_config = build(sdk, repo, Path(tmp), maven, java)
            print('OFFICIAL_SDK_PROJECT_COMPILE_PASS', flush=True)
            if a.compile_only: return 0
            cp = os.pathsep.join((str(classes), str(deps / '*')))
            home = out.parent / '.jforex-home'
            home.mkdir(mode=0o700, exist_ok=True)
            home.chmod(0o700)
            command = [java, '-Duser.home='+str(home), '-Dlog4j.configuration=file:'+str(log_config), '-cp', cp, 'JForexProbe', str(out)]
            return subprocess.run(command, cwd=project, timeout=300).returncode
    except (OSError, ValueError, subprocess.SubprocessError):
        print('JFOREX_LAUNCH_BLOCKED; inspect local SDK/build/network diagnostics privately')
        return 2


if __name__ == '__main__':
    raise SystemExit(main())

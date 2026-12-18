"""Linux GCC/Clang dynamic sanitizer evidence, offline and diagnostic only."""
import argparse
import hashlib
import json
import re
import shlex
import subprocess
from pathlib import Path
from native_gate_artifacts import COMMANDS, file_record, need

TARGETS = sorted({a for spec in COMMANDS.values() for a in spec if a.startswith('test_')})


def cache_value(cache, name):
    rows = [line.split('=', 1)[1] for line in cache.splitlines()
            if re.match(re.escape(name)+r':[^=]+=.*', line)]
    need(len(rows) == 1, 'missing/duplicate cache field: '+name)
    return rows[0]


def sanitize_flags(args):
    enabled = set()
    for arg in args:
        if arg.startswith('-fsanitize='):
            enabled.update(arg.split('=',1)[1].split(','))
        elif arg.startswith('-fno-sanitize='):
            raise ValueError('explicit sanitizer disable')
        elif arg.startswith('@') or arg.startswith(('-Xclang', '-fplugin', '-fsanitize-ignorelist', '-fsanitize-blacklist')):
            raise ValueError('opaque compiler arguments')
    return enabled


def compilation_inventory(raw, repo, build, compiler, sanitized):
    rows = json.loads(raw)
    need(type(rows) is list and 0 < len(rows) <= 10000, 'compile inventory')
    result = []
    for row in rows:
        cwd = Path(row['directory']).resolve(strict=True)
        need(cwd.is_relative_to(build), 'compile directory outside build')
        source = (cwd/row['file']).resolve(strict=True)
        need(source.is_relative_to(repo) and source.suffix == '.c', 'unexpected compile source')
        args = row.get('arguments') if 'arguments' in row else shlex.split(row['command'])
        need(type(args) is list and len(args)>1 and all(type(a) is str for a in args), 'compiler arguments')
        need(Path(args[0]).resolve(strict=True) == compiler, 'compiler substitution')
        flags = sanitize_flags(args[1:])
        need(flags == ({'address','undefined'} if sanitized else set()), 'unexpected sanitizer compile flags')
        result.append(dict(source=str(source.relative_to(repo)), arguments=args,
                           directory=str(cwd.relative_to(build)), source_record=file_record(source)))
    need(len({(r['source'],tuple(r['arguments']),r['directory']) for r in result}) == len(result), 'duplicate compilation entry')
    return result


def elf_evidence(path, sanitized, readelf):
    before = file_record(path)
    with path.open('rb') as f: need(f.read(4) == b'\x7fELF', 'not ELF')
    dynamic = subprocess.check_output([str(readelf),'-W','-d',str(path)],text=True)
    symbols = subprocess.check_output([str(readelf),'-W','--dyn-syms',str(path)],text=True)
    libs = sorted(set(re.findall(r'\(NEEDED\).*?\[([^\]]+)\]',dynamic)))
    imports = sorted({s for s in re.findall(r'\bUND\s+(__[A-Za-z0-9_]+)',symbols)
                      if s.startswith(('__asan_','__ubsan_'))})
    asan = any(re.fullmatch(r'libasan\.so(?:\.\d+)*',v) for v in libs)
    ubsan = any(re.fullmatch(r'libubsan\.so(?:\.\d+)*',v) for v in libs)
    # Require instrumentation hooks, not simply sanitizer runtime linkage.
    a_hooks = any(s.startswith(('__asan_report_', '__asan_load', '__asan_store')) for s in imports)
    u_hooks = any(s.startswith('__ubsan_handle_') for s in imports)
    if sanitized:
        need(asan and ubsan and '__asan_init' in imports and a_hooks and u_hooks, 'missing dynamic sanitizer instrumentation: '+path.name)
    else:
        need(not asan and not ubsan and not imports, 'sanitizer evidence in release: '+path.name)
    need(before == file_record(path), 'binary changed during ELF review')
    return dict(binary=before,needed=libs,sanitizer_imports=imports)


def inspect(repo, build, report_path, trusted, readelf_path):
    repo,build = Path(repo).resolve(strict=True),Path(build).resolve(strict=True)
    need(not build.is_relative_to(repo),'out-of-tree build required')
    raw=Path(report_path).read_bytes()
    need(re.fullmatch('[0-9a-f]{64}',trusted) is not None and hashlib.sha256(raw).hexdigest()==trusted,'reviewed gate report pin')
    r=json.loads(raw); sanitized=r['sanitized']
    need(r['schema']=='TBNATIVEEXECGATE01' and r['status']=='SYNTHETIC_NATIVE_GATE_PASS' and type(sanitized) is bool and
         re.fullmatch('[0-9a-f]{40}',r['revision']) is not None and
         all(r[k] is False for k in ('real_data','source_authenticated','training_qualified','order_authorized','production_qualified')), 'gate identity/flags')
    need(set(r['tests']) == set(COMMANDS), 'gate tests')
    cache=build/'CMakeCache.txt'; db=build/'compile_commands.json'
    cache_pin=file_record(cache); db_pin=file_record(db)
    need(cache_pin==r['cmake_cache'], 'cache changed')
    text=cache.read_text()
    need(cache_value(text,'CMAKE_HOME_DIRECTORY')==str(repo) and cache_value(text,'CMAKE_EXPORT_COMPILE_COMMANDS')=='ON', 'cache paths/export')
    need(cache_value(text,'TB_SANITIZE')==('ON' if sanitized else 'OFF'), 'cache sanitizer mode')
    compiler=Path(cache_value(text,'CMAKE_C_COMPILER')).resolve(strict=True)
    readelf=Path(readelf_path).resolve(strict=True)
    need(compiler.is_file() and readelf.is_file(),'toolchain paths')
    tools={str(p):dict(record=file_record(p),version=subprocess.check_output([str(p),'--version'],text=True).splitlines()[0]) for p in (compiler,readelf)}
    inv=compilation_inventory(db.read_text(),repo,build,compiler,sanitized)
    binaries={}
    for t in TARGETS:
        p=build/t; need(p.resolve(strict=True)==p,'binary symlink')
        binaries[t]=elf_evidence(p,sanitized,readelf)
        need(binaries[t]['binary']==r['artifacts']['binary/'+t], 'gate binary changed')
    need(cache_pin==file_record(cache) and db_pin==file_record(db) and all(file_record(Path(p))==v['record'] for p,v in tools.items()),'toolchain evidence changed')
    return dict(schema='TBNATIVETOOLCHAIN01',revision=r['revision'],sanitized=sanitized,gate_report_sha256=trusted,
                status='DYNAMIC_SANITIZER_EVIDENCE_ONLY',cache=cache_pin,compile_database=db_pin,
                tools=tools,configured_compilations=inv,binaries=binaries,
                real_data=False,source_authenticated=False,training_qualified=False,order_authorized=False,production_qualified=False)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for a in ('repo','build','report','report-pin','readelf'): p.add_argument('--'+a,required=True)
    a=p.parse_args();print(json.dumps(inspect(a.repo,a.build,a.report,a.report_pin,a.readelf),sort_keys=True))

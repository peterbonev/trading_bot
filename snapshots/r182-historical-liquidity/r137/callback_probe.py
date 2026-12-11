"""One bounded read-only native callback diagnostic; no orders or polling."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[1]
for d in ('r114d','r114e','r114f'):
    sys.path.insert(0,str(ROOT/d))
import run_persistent as build
from supervise import environment_credentials, credentials_frame, run_child, stop_signal
from account_lease import account_lease

def main():
    if len(sys.argv)!=4:raise ValueError('deps jdk8-home runtime-home')
    os.umask(0o077)
    user,pw,account=environment_credentials()
    frame=credentials_frame(user,pw,account);del user,pw
    env=build.clean_env(True);java=str(Path(sys.argv[3]).resolve()/'bin/java');javac=str(Path(sys.argv[2]).resolve()/'bin/javac')
    version=subprocess.run([java,"-version"],capture_output=True,text=True,check=True,env=env,timeout=10).stderr
    mode="java8" if 'version "1.8.' in version else "java17" if 'version "17.' in version else None
    if mode is None:raise ValueError("unexpected runtime")
    jars=build.jar_inventory(Path(sys.argv[1]).resolve())
    base=ROOT/'local_data'/'r137'
    base.mkdir(parents=True,exist_ok=True,mode=0o700)
    if base.is_symlink() or base.stat().st_mode&0o077:raise ValueError()
    output=base/(mode+"-callbacks")
    if output.exists():raise ValueError()
    signal.signal(signal.SIGTERM,stop_signal);signal.signal(signal.SIGHUP,stop_signal)
    sources=('r137/CallbackProbe8.java',)
    with account_lease(account) as fd,tempfile.TemporaryDirectory(prefix='r132-feed-') as name:
        cp=os.pathsep.join(map(str,jars));work=Path(name)
        subprocess.run([javac,'-source','8','-target','8','-cp',cp,'-d',str(work),*[str(ROOT/s) for s in sources]],env=env,cwd=work,check=True,timeout=60)
        import hashlib
        print('PROBE_CLASS_DIGESTS',[(p.name,hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(work.glob('CallbackProbe8*.class'))],flush=True)
        code=run_child([java,'-Djava.awt.headless=true','-Duser.home='+str(work),'-cp',str(work)+os.pathsep+cp,'CallbackProbe8',str(output)],frame,work,env,fd,quiet=True,timeout=180)
        import re
        counts={}
        exception_types=set()
        hosts=set()
        for p in work.rglob('*.log'):
            if not p.is_file() or p.is_symlink() or p.stat().st_size>16*1024*1024:continue
            log=p.read_text(errors='replace')
            for k,pattern in {'network_unreachable':r'Network is unreachable','connect_timeout':r'ConnectTimeoutException|connect timed out','connection_refused':r'Connection refused','unknown_host':r'UnknownHostException','socket_timeout':r'SocketTimeoutException','ssl_error':r'SSLHandshakeException|SSLException','api_connect':r'Trying connect to API','exception':r'Exception'}.items():
                counts[k]=counts.get(k,0)+len(re.findall(pattern,log,re.I))
            exception_types.update(re.findall(r'\b(?:[a-zA-Z_$][a-zA-Z0-9_$]*\.)+(?:[A-Za-z_$][A-Za-z0-9_$]*Exception|[A-Za-z_$][A-Za-z0-9_$]*Error)\b',log))
            hosts.update(re.findall(r'(?i)\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.dukascopy\.com(?::[0-9]{1,5})?\b',log))
        print('SDK_LOG_EXCEPTION_TYPES',sorted(exception_types))
        print('SDK_LOG_COUNTS',counts)
        print('SDK_LOG_VENDOR_HOSTS',sorted(hosts))
        print('FEED_PROCESS_EXIT',code)
        if (output/'quote.status').is_file():print((output/'quote.status').read_text())
        return code if code in (0,2) else 2
if __name__=='__main__':
    try:sys.exit(main())
    except (OSError,ValueError,subprocess.SubprocessError,KeyboardInterrupt):print('FEED_LAUNCH_HOLD');sys.exit(2)

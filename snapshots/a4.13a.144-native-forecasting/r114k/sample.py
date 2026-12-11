"""Single bounded broker sample; no order calls or raw SDK log output."""
import os
from pathlib import Path
import sys
import tempfile
import subprocess
import signal
ROOT=Path(__file__).resolve().parents[1]
for d in ('r114d','r114e','r114f'):
    sys.path.insert(0,str(ROOT/d))
import run_persistent as build
from supervise import environment_credentials, credentials_frame, run_child, stop_signal
from account_lease import account_lease
SOURCES=(*build.SOURCES,'r101/DemoSession.java','r94/DukascopyHistory.java','r104/JForexProbe.java','r114k/HistorySample.java')

def main():
    os.umask(0o077)
    user,pw,account=environment_credentials()
    frame=credentials_frame(user,pw,account)
    del user,pw
    env=build.clean_env(True)
    java,javac=build.java_tools()
    deps=Path(sys.argv[1]).resolve()
    jars=build.jar_inventory(deps)
    output=ROOT/'local_data'/'r114k'
    output.mkdir(parents=True,exist_ok=True,mode=0o700)
    if output.is_symlink() or output.stat().st_mode&0o077: raise ValueError('private output required')
    symbols=sys.argv[2:]
    if len(symbols)>1 or (symbols and symbols[0] not in ('XAUUSD','XAGUSD')): raise ValueError('invalid symbol')
    sample=output/('raw-'+symbols[0].lower() if symbols else 'raw')
    if sample.exists(): raise ValueError('sample already exists')
    signal.signal(signal.SIGTERM,stop_signal)
    signal.signal(signal.SIGHUP,stop_signal)
    with account_lease(account) as fd, tempfile.TemporaryDirectory(prefix='r114k-') as name:
        work=Path(name)
        cp=os.pathsep.join(map(str,jars))
        subprocess.run([javac,'--release','17','-cp',cp,'-d',str(work),*[str(ROOT/s) for s in SOURCES]],env=env,cwd=work,check=True,timeout=60)
        code=run_child([java,'-Djava.awt.headless=true','-Duser.home='+str(work),'-cp',str(work)+os.pathsep+cp,'HistorySample',str(sample),*symbols],frame,work,env,fd,quiet=True,timeout=220)
        print('HISTORY_PROCESS_EXIT',code)
        for f in ('auth.status','current.status','counts.status','result.status'):
            p=sample/f
            if p.is_file():print(p.read_text().strip())
        return code if code in (0,2) else 2
if __name__=='__main__':
    try:sys.exit(main())
    except (OSError,ValueError,subprocess.SubprocessError,KeyboardInterrupt):
        print('HISTORY_SAMPLE_HOLD');sys.exit(2)

"""Bounded read-only gateway qualification, with existing secret pipe and account lease."""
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
    if len(sys.argv)!=2:raise ValueError()
    os.umask(0o077)
    user,pw,account=environment_credentials()
    frame=credentials_frame(user,pw,account);del user,pw
    env=build.clean_env(True);java,javac=build.java_tools()
    jars=build.jar_inventory(Path(sys.argv[1]).resolve())
    base=ROOT/'local_data'/'r131'
    base.mkdir(parents=True,exist_ok=True,mode=0o700)
    if base.is_symlink() or base.stat().st_mode&0o077:raise ValueError()
    output=base/'probe-r132-reconcile'
    if output.exists():raise ValueError()
    signal.signal(signal.SIGTERM,stop_signal);signal.signal(signal.SIGHUP,stop_signal)
    sources=(*build.SOURCES,'r101/DemoSession.java','r94/DukascopyHistory.java','r131/NativeGateway.java','r131/LocalGateway.java','r131/GatewayProbe.java')
    with account_lease(account) as fd,tempfile.TemporaryDirectory(prefix='r131-') as name:
        cp=os.pathsep.join(map(str,jars));work=Path(name)
        subprocess.run([javac,'--release','17','-cp',cp,'-d',str(work),*[str(ROOT/s) for s in sources]],env=env,cwd=work,check=True,timeout=60)
        code=run_child([java,'-Djava.awt.headless=true','-Duser.home='+str(work),'-cp',str(work)+os.pathsep+cp,'GatewayProbe',str(output)],frame,work,env,fd,quiet=True,timeout=190)
        print('GATEWAY_PROCESS_EXIT',code)
        for f in ('probe.status','socket.status','quote.status','order-history.status','result.status'):
            p=output/f
            if p.is_file():print(p.read_text().strip())
        print('TICK_ROWS',sum(sum(1 for _ in p.open()) for p in output.glob('ticks-*.tsv')))
        print('BAR_ROWS',sum(sum(1 for _ in p.open()) for p in output.glob('bars-*.tsv')))
        return code if code in (0,2) else 2
if __name__=='__main__':
    try:sys.exit(main())
    except (OSError,ValueError,subprocess.SubprocessError,KeyboardInterrupt):print('GATEWAY_LAUNCH_HOLD');sys.exit(2)

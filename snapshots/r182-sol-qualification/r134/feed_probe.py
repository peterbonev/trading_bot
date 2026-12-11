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
    if len(sys.argv)!=2:raise ValueError()
    os.umask(0o077)
    user,pw,account=environment_credentials()
    frame=credentials_frame(user,pw,account);del user,pw
    env=build.clean_env(True);java,javac=build.java_tools()
    jars=build.jar_inventory(Path(sys.argv[1]).resolve())
    base=ROOT/'local_data'/'r134'
    base.mkdir(parents=True,exist_ok=True,mode=0o700)
    if base.is_symlink() or base.stat().st_mode&0o077:raise ValueError()
    output=base/'demo-feed'
    if output.exists():raise ValueError()
    signal.signal(signal.SIGTERM,stop_signal);signal.signal(signal.SIGHUP,stop_signal)
    sources=(*build.SOURCES,'r101/DemoSession.java','r94/DukascopyHistory.java','r131/NativeGateway.java','r131/LocalGateway.java','r131/GatewayProbe.java','r134/DemoFeedProbe.java')
    with account_lease(account) as fd,tempfile.TemporaryDirectory(prefix='r132-feed-') as name:
        cp=os.pathsep.join(map(str,jars));work=Path(name)
        subprocess.run([javac,'--release','17','-cp',cp,'-d',str(work),*[str(ROOT/s) for s in sources]],env=env,cwd=work,check=True,timeout=60)
        code=run_child([java,'-Djava.awt.headless=true','-Duser.home='+str(work),'-cp',str(work)+os.pathsep+cp,'DemoFeedProbe',str(output)],frame,work,env,fd,quiet=True,timeout=145)
        print('FEED_PROCESS_EXIT',code)
        if (output/'feed.status').is_file():print((output/'feed.status').read_text())
        return code if code in (0,2) else 2
if __name__=='__main__':
    try:sys.exit(main())
    except (OSError,ValueError,subprocess.SubprocessError,KeyboardInterrupt):print('FEED_LAUNCH_HOLD');sys.exit(2)

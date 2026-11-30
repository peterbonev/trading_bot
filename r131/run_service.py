"""Private persistent JForex SDK process. No application polling or automatic orders."""
import argparse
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
from supervise import environment_credentials, credentials_frame, run_child, stop_signal, supervise
from account_lease import account_lease

def require_persistent_filesystem(state):
    result=subprocess.run(['findmnt','-n','-T',str(state),'-o','FSTYPE'],capture_output=True,text=True,check=True,timeout=5)
    kind=result.stdout.strip()
    if not kind or kind in ('overlay','overlayfs','tmpfs','ramfs','devtmpfs','squashfs','fuse','fuseblk') or len(kind.split())!=1:
        raise ValueError('demo execution requires a separately qualified persistent filesystem')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('deps',type=Path)
    parser.add_argument('state',type=Path,help='private state on durable storage; not the source tree')
    parser.add_argument('--demo-policy',type=Path,help='explicit demo-only permit; omit for read-only')
    args=parser.parse_args()
    os.umask(0o077)
    user,pw,account=environment_credentials()
    frame=credentials_frame(user,pw,account);del user,pw
    env=build.clean_env(True);java,javac=build.java_tools()
    jars=build.jar_inventory(args.deps.resolve())
    if args.state.is_symlink():raise ValueError('state symlink')
    state=args.state.resolve()
    # Do not let generated account or order data enter the Git checkout.
    if state==ROOT or ROOT in state.parents:raise ValueError('state outside checkout required')
    state.mkdir(parents=True,exist_ok=True,mode=0o700)
    if state.stat().st_uid!=os.getuid() or state.stat().st_mode&0o077:raise ValueError('private state required')
    if args.demo_policy:
        policy=args.demo_policy.resolve(strict=True)
        if args.demo_policy.is_symlink() or not policy.is_file() or policy.stat().st_uid!=os.getuid() or policy.stat().st_mode&0o077:raise ValueError('private policy required')
        if state==Path('/tmp') or Path('/tmp') in state.parents:raise ValueError('demo execution journal must not be in /tmp')
        require_persistent_filesystem(state)
        # Filesystem check is necessary, not sufficient, for independently verified durability.
        extra=['--demo-policy',str(policy)]
    else:extra=[]
    signal.signal(signal.SIGTERM,stop_signal);signal.signal(signal.SIGHUP,stop_signal)
    sources=(*build.SOURCES,'r101/DemoSession.java','r94/DukascopyHistory.java',
             'r131/NativeGateway.java','r131/LocalGateway.java','r131/GatewayProbe.java','r131/GatewayService.java')
    with account_lease(account) as fd,tempfile.TemporaryDirectory(prefix='r131-service-') as name:
        work=Path(name);cp=os.pathsep.join(map(str,jars))
        subprocess.run([javac,'--release','17','-cp',cp,'-d',str(work),*[str(ROOT/s) for s in sources]],env=env,cwd=work,check=True,timeout=60)
        def run():
            if (state/'gateway.sock').exists():return 2  # stale socket needs operator reconciliation
            with tempfile.TemporaryDirectory(dir=work,prefix='session-') as session:
                cmd=[java,'-Djava.awt.headless=true','-Duser.home='+session,'-cp',str(work)+os.pathsep+cp,'GatewayService',str(state),*extra]
                return run_child(cmd,frame,session,env,fd,quiet=True)
        print('PRIVATE_GATEWAY_MODE', 'DEMO_EXPLICIT' if extra else 'READ_ONLY',flush=True)
        return supervise(run)
if __name__=='__main__':
    try:sys.exit(main())
    except KeyboardInterrupt:sys.exit(130)
    except (ValueError,OSError,subprocess.SubprocessError):print('GATEWAY_SERVICE_HOLD',file=sys.stderr);sys.exit(2)

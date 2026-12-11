"""Strict local synthetic order lifecycle. No external endpoint or real credentials."""
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import sqlite3
from mock_replay_tls import listener, Reader, packet, check

def peer(remote,ctx,result,drop):
    try:
        conn,_=remote.accept()
        with ctx.wrap_socket(conn,server_side=True) as tls:
            tls.settimeout(20);reader=Reader(tls);seq=1;stage=0;expected=1
            def send(t,fields=()):
                nonlocal seq
                tls.sendall(packet('MOCK_LIFECYCLE',seq,t,fields));seq+=1
            while True:
                m=dict(reader.read());t=m['35']
                check(m['49']=='MOCK_LIFECYCLE' and m['56']=='MOCK_SERVER' and int(m['34'])==expected,'session')
                expected+=1
                if t=='A':send('A',[(98,0),(108,30),(141,'Y')])
                elif t in ('D','G','F'):
                    check(stage<4,'unexpected mutation')
                    want=[('D','fixture-new'),('G','fixture-amend'),('F','fixture-cancel'),('D','fixture-market')][stage]
                    check((t,m['11'])==want and m['55']=='EUR/USD','command')
                    if stage in (1,2):check(m['37']=='fixture-order' and m['41']==['fixture-new','fixture-amend'][stage-1],'previous order')
                    if stage in (0,1):check(m['40']=='2' and m['38']=='1500' and m['44']==['1.09','1.08'][stage] and m['54']=='1','pending fields')
                    if stage==3:check(m['40']=='1' and m['38']=='1000' and m['54']=='2' and '44' not in m,'market fields')
                    if drop:
                        check(stage==0,'drop scope');result.append(True);return
                    fields=[(37,'fixture-order' if stage<3 else 'fixture-market-order'),(17,'fixture-exec-'+str(stage)),(11,m['11']),(150,'I'),(39,['A','A','4','2'][stage]),(55,'EUR/USD'),(54,['1','1','7','2'][stage]),(40,'2' if stage<3 else '1'),(14,'0' if stage<3 else '1000'),(151,'1500' if stage<2 else '0'),(6,'0' if stage<3 else '1.1'),(38,'1500' if stage<3 else '1000')]
                    if stage<2:fields.append((44,m['44']))
                    if stage in (1,2):fields.append((41,m['41']))
                    send('8',fields);stage+=1
                elif t=='5':send('5');break
                else:raise RuntimeError('unexpected fixture message')
            check(stage==4,'lifecycle incomplete');result.append(True)
    except Exception as e:result.append(type(e).__name__+': '+str(e))
    finally:remote.close()

def main():
    check(len(sys.argv) in (3,4),'binary dictionary [drop]')
    drop=len(sys.argv)==4 and sys.argv[3]=='drop'
    os.umask(0o077)
    binary,dictionary=[str(Path(x).resolve()) for x in sys.argv[1:3]]
    with tempfile.TemporaryDirectory(prefix='r141-lifecycle-') as name:
        work=Path(name);cert=work/'cert.pem';key=work/'key.pem'
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost','-keyout',str(key),'-out',str(cert)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.minimum_version=ssl.TLSVersion.TLSv1_2;ctx.load_cert_chain(cert,key)
        remote=listener();local=listener();port=local.getsockname()[1]
        cfg=work/'tunnel.conf';cfg.write_text(f'foreground = yes\nclient = yes\nsslVersionMin = TLSv1.2\nverifyChain = yes\ncheckHost = localhost\nCAfile = {cert}\n[fixture]\naccept = 127.0.0.1:{port}\nconnect = 127.0.0.1:{remote.getsockname()[1]}\n')
        local.close();result=[];thread=threading.Thread(target=peer,args=(remote,ctx,result,drop),daemon=True);thread.start()
        store=work/'store';store.mkdir()
        with (work/'tunnel.log').open('wb') as log:
            tunnel=subprocess.Popen(['stunnel',str(cfg)],stdout=log,stderr=log)
            try:
                time.sleep(.5);check(tunnel.poll() is None,'TLS startup')
                p=subprocess.run([binary,dictionary,str(store),str(port)],capture_output=True,text=True,timeout=35)
                print(p.stdout.strip());print(p.stderr.strip());thread.join(5);print('LIFECYCLE_MOCK_PEER',result)
                check(p.returncode==(2 if drop else 0) and result==[True],'fixture failed')
                with sqlite3.connect(store/'events.sqlite') as db:
                    check(db.execute('SELECT COUNT(*) FROM intents').fetchone()==(1 if drop else 4,),'intents')
                    check(db.execute('SELECT COUNT(*) FROM receipts').fetchone()==(0 if drop else 4,),'receipts')
                print('FIX_MOCK_LOST_ACK_UNRESOLVED_PASS' if drop else 'FIX_MOCK_TLS_DURABLE_LIFECYCLE_PASS')
            finally:
                tunnel.terminate()
                try:tunnel.wait(5)
                except subprocess.TimeoutExpired:tunnel.kill();tunnel.wait()
if __name__=='__main__':main()

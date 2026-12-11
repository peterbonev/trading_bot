"""Reject wrong DNS identity and untrusted certificate before forwarding app data."""
import os
from pathlib import Path
import socket
import ssl
import subprocess
import tempfile
import threading
import time
from mock_tls import listener,check

def cert(work,name):
    pem=work/(name+'.pem');key=work/(name+'.key')
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost','-keyout',str(key),'-out',str(pem)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
    return pem,key

def trial(work,ctx,ca,hostname,label):
    remote=listener();local=listener();port=local.getsockname()[1]
    result={'accepted':False,'data':None}
    def serve():
        try:
            sock,_=remote.accept();result['accepted']=True
            with sock:
                sock.settimeout(8)
                try:
                    with ctx.wrap_socket(sock,server_side=True) as tls:result['data']=tls.recv(4096)
                except (ssl.SSLError,ConnectionResetError,BrokenPipeError):result['data']=b''
        finally:remote.close()
    thread=threading.Thread(target=serve,daemon=True);thread.start()
    config=work/(label+'.conf')
    config.write_text(f'foreground = yes\nclient = yes\nsslVersionMin = TLSv1.2\nverifyChain = yes\ncheckHost = {hostname}\nCAfile = {ca}\n[test]\naccept = 127.0.0.1:{port}\nconnect = 127.0.0.1:{remote.getsockname()[1]}\n')
    local.close()
    with (work/(label+'.log')).open('wb') as log:
        tunnel=subprocess.Popen(['stunnel',str(config)],stdout=log,stderr=log)
        try:
            time.sleep(.5);check(tunnel.poll() is None,'tunnel startup')
            with socket.create_connection(('127.0.0.1',port),timeout=5) as s:
                try:s.sendall(b'fixture-no-secret');check(s.recv(4096)==b'','unexpected response')
                except (ConnectionResetError,BrokenPipeError):pass
            thread.join(10)
            check(result['accepted'] and result['data']==b'','certificate rejection unverified')
            print(label+'_PASS')
        finally:
            tunnel.terminate()
            try:tunnel.wait(5)
            except subprocess.TimeoutExpired:tunnel.kill();tunnel.wait()
def main():
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix='r139-cert-') as name:
        work=Path(name);pem,key=cert(work,'server');other,_=cert(work,'other')
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.minimum_version=ssl.TLSVersion.TLSv1_2;ctx.load_cert_chain(pem,key)
        trial(work,ctx,pem,'wrong.invalid','TLS_WRONG_HOST_REJECT')
        trial(work,ctx,other,'localhost','TLS_UNTRUSTED_CERT_REJECT')
if __name__=='__main__':main()

"""Local-only TLS mock; no broker endpoints, real credentials or order submissions."""
import datetime as dt
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time

SOH=b'\x01'
def check(b,why):
    if not b:raise RuntimeError(why)
def packet(sender,seq,kind,fields=()):
    timestamp=dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d-%H:%M:%S.%f')[:-3]
    body=b''.join(f'{k}={v}'.encode()+SOH for k,v in [(35,kind),(49,'MOCK_SERVER'),(56,sender),(34,seq),(52,timestamp),*fields])
    prefix=b'8=FIX.4.4'+SOH+b'9='+str(len(body)).encode()+SOH+body
    return prefix+b'10='+f'{sum(prefix)%256:03}'.encode()+SOH

class Reader:
    def __init__(self,sock):self.sock=sock;self.buffer=b''
    def read(self):
        while True:
            x=self.buffer.split(SOH,2)
            if len(x)==3:
                check(x[0]==b'8=FIX.4.4' and x[1].startswith(b'9='),'framing')
                n=int(x[1][2:]);check(0<n<65536,'length')
                i=len(x[0])+len(x[1])+2+n
                if len(self.buffer)>=i+7:
                    raw=self.buffer[:i+7];self.buffer=self.buffer[i+7:]
                    check(raw[i:i+3]==b'10=' and raw[-1:]==SOH and sum(raw[:i])%256==int(raw[i+3:i+6]),'checksum')
                    return [tuple(f.decode().split('=',1)) for f in raw[:-1].split(SOH)]
            data=self.sock.recv(8192)
            if not data:raise EOFError()
            self.buffer+=data;check(len(self.buffer)<131072,'buffer limit')

def listener():
    s=socket.socket();s.bind(('127.0.0.1',0));s.listen(1);s.settimeout(25);return s

def peer(listener,context,sender,result,gap):
    try:
        conn,_=listener.accept()
        with context.wrap_socket(conn,server_side=True) as sock:
            sock.settimeout(22);reader=Reader(sock);seq=1;expected=1;seen=set();missing=None
            def send(kind,fields=()):
                nonlocal seq
                raw=packet(sender,seq,kind,fields);seq+=1;sock.sendall(raw)
            while True:
                fields=reader.read();m=dict(fields);t=m['35']
                check(m['49']==sender and m['56']=='MOCK_SERVER','session identity')
                check(int(m['34'])==expected,'client sequence');expected+=1
                if t=='A':
                    check('553' not in m and '554' not in m and m['141']=='Y' and m['108']=='30','mock logon')
                    send('A',[(98,0),(108,30),(141,'Y')])
                    send('1',[(112,'ping-'+sender)])
                    if sender=='MOCK_FEED':
                        for pair in ('EUR/USD','GBP/USD'):send('AI',[(55,pair),(117,'fixture1'),(537,1)])
                elif t=='0':
                    if m.get('112')=='ping-'+sender:seen.add('heartbeat')
                elif t=='V':
                    pair=m['55'];rid=m['262']
                    check(sender=='MOCK_FEED' and pair in ('EUR/USD','GBP/USD') and rid.startswith('r') and m['263']=='1' and m['264']=='1' and m['265']=='0' and m['146']=='1' and m['267']=='2','subscription')
                    check([v for k,v in fields if k=='269']==['0','1'],'sides')
                    check(pair not in seen,'duplicate subscription')
                    if gap and pair=='EUR/USD':missing=seq;seq+=1
                    for bid,ask in (('1.10000','1.10002'),('1.10003','1.10005')):
                        raw=packet(sender,seq,'W',[(55,pair),(262,rid),(268,2),(269,0),(270,bid),(271,'1000000'),(273,'12:00:00.000'),(269,1),(270,ask),(271,'1000000'),(273,'12:00:00.000')]);seq+=1
                        sock.sendall(raw[:13]);time.sleep(.02);sock.sendall(raw[13:])
                    seen.add(pair)
                elif t=='2':
                    check(sender=='MOCK_FEED' and gap and missing is not None and int(m['7'])==missing and (int(m['16'])==0 or int(m['16'])>=missing),'resend request')
                    now=dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d-%H:%M:%S.%f')[:-3]
                    sock.sendall(packet(sender,missing,'4',[(43,'Y'),(122,now),(123,'Y'),(36,missing+1)]))
                    missing=None;seen.add('gapfill')
                elif t=='U7':
                    check(sender=='MOCK_TRADE' and '1' not in m,'account request')
                    send('U2',[(15,'USD'),(7004,sender),(7005,100),(7006,95),(7007,100)]);seen.add('account')
                elif t=='AF':
                    check(sender=='MOCK_TRADE' and m['585']=='7' and m['584'].startswith('i'),'mass status')
                    # Coalesced messages test TCP frame separation.
                    raw=packet(sender,seq,'U3',[(55,'EUR/USD'),(44,'1.1'),(7004,sender),(7008,-1000)])
                    raw+=packet(sender,seq+1,'8',[(37,'order1'),(17,'exec1'),(150,'I'),(39,2),(55,'EUR/USD'),(54,1),(14,1000),(151,500),(6,'1.1')]);seq+=2
                    sock.sendall(raw);seen.add('inventory')
                elif t=='5':
                    send('5');seen.add('logout');break
                else:raise RuntimeError('unexpected client type '+t)
            required={'heartbeat','logout','EUR/USD','GBP/USD'} if sender=='MOCK_FEED' else {'heartbeat','logout','account','inventory'}
            if gap and sender=='MOCK_FEED':required.add('gapfill')
            check(required<=seen,'missing events')
            result[sender]='PASS'
    except Exception as e:result[sender]=type(e).__name__+': '+str(e)
    finally:listener.close()

def main():
    check(len(sys.argv) in (3,4),'binary dictionary [gap]')
    gap=len(sys.argv)==4 and sys.argv[3]=='gap'
    binary,dictionary=map(lambda x:str(Path(x).resolve()),sys.argv[1:3])
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix='r139-mock-') as name:
        work=Path(name);cert=work/'cert.pem';key=work/'key.pem'
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost','-keyout',str(key),'-out',str(cert)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.minimum_version=ssl.TLSVersion.TLSv1_2;ctx.load_cert_chain(cert,key)
        remote=[listener(),listener()];local=[listener(),listener()]
        ports=[s.getsockname()[1] for s in local]
        config='foreground = yes\nclient = yes\nsslVersionMin = TLSv1.2\nverifyChain = yes\ncheckHost = localhost\nCAfile = '+str(cert)+'\n'
        for i,s in enumerate(remote):
            config+=f'\n[session{i}]\naccept = 127.0.0.1:{ports[i]}\nconnect = 127.0.0.1:{s.getsockname()[1]}\n'
        cfg=work/'tunnel.conf';cfg.write_text(config)
        for s in local:s.close()
        result={};threads=[threading.Thread(target=peer,args=(s,ctx,sender,result,gap),daemon=True) for s,sender in zip(remote,['MOCK_FEED','MOCK_TRADE'])]
        for t in threads:t.start()
        (work/'store').mkdir()
        with (work/'tunnel.log').open('wb') as log:
            tunnel=subprocess.Popen(['stunnel',str(cfg)],stdout=log,stderr=log)
            try:
                time.sleep(.5);check(tunnel.poll() is None,'TLS tunnel startup')
                config=work/'client.conf'
                config.write_text('\n'.join(['READ_ONLY','MOCK_FEED','MOCK_TRADE','MOCK_SERVER','MOCK_TRADE',dictionary,str(work/'store'),' '.join(map(str,ports)),'3','EUR/USD GBP/USD'])+'\n')
                p=subprocess.run([binary,str(config)],capture_output=True,text=True,timeout=35)
                print(p.stdout.strip());print(p.stderr.strip())
                for t in threads:t.join(5)
                print('MOCK_TLS_PEER_RESULTS',result)
                check(p.returncode==0 and result=={'MOCK_FEED':'PASS','MOCK_TRADE':'PASS'},'TLS session qualification')
                check(not list((work/'store').glob('*.seqnums')),'memory session store')
                print('FIX_TLS_DUAL_SESSION_PASS')
                print('FIX_HEARTBEAT_TESTREQUEST_PASS')
                print('FIX_FRAGMENT_COALESCE_PASS')
                print('FIX_NO_PERSISTENT_RAW_SESSION_STORE_PASS')
                if gap:print('FIX_SEQUENCE_GAP_REQUEST_AND_GAPFILL_PASS')
                from bridge import export
                import json
                out=work/'export'
                receipt=export(work/'store',out)
                check(receipt['observations']==4 and receipt['symbols']==['EUR/USD','GBP/USD'],'accepted snapshots')
                check(receipt['market_coverage_verified'] is False,'coverage not inferred')
                rows=[json.loads(line) for line in (out/'quotes.jsonl').read_text().splitlines()]
                check(all(x['bid_volume']==-1 and x['ask_volume']==-1 for x in rows),'no traded volume fabrication')
                check('PRICE_CHANGES 2' in p.stdout and 'OBSERVATIONS 4' in p.stdout,'price movement')
                print('FIX_MULTI_SYMBOL_VALIDATED_EXPORT_PASS')
            finally:
                tunnel.terminate()
                try:tunnel.wait(5)
                except subprocess.TimeoutExpired:tunnel.kill();tunnel.wait()
if __name__=='__main__':main()

"""Local-only TLS mock; no broker endpoints, real credentials or order submissions."""
import datetime as dt
import sqlite3
from retry import retry_allowed,run_recovery
from r153.service import run
from r153.status import compare_fixture
from r149.portfolio import Account,Exposure,Order
from bridge import unpack
from decimal import Decimal
from orchestrator import accepted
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

def peer(listener,context,sender,result,mode,ready,requests):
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
                    if mode=='reject' and sender=='MOCK_FEED':
                        send('5',[(58,'fixture rejection')]);result[sender]='REJECTED';return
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
                    requests.append(rid)

                    for bid,ask in (('1.10000','1.10002'),('1.10003','1.10005')):
                        raw=packet(sender,seq,'W',[(55,pair),(262,rid),(268,2),(269,0),(270,bid),(271,'1000000'),(273,'12:00:00.000'),(269,1),(270,ask),(271,'1000000'),(273,'12:00:00.000')]);seq+=1
                        sock.sendall(raw[:13]);time.sleep(.02);sock.sendall(raw[13:])
                    if pair=='EUR/USD':
                        send('AI',[(55,pair),(117,'restricted'),(537,2)])
                        send('W',[(55,pair),(262,rid),(268,2),(269,0),(270,'1.2'),(271,'1000000'),(273,'12:00:00.000'),(269,1),(270,'1.20002'),(271,'1000000'),(273,'12:00:00.000')])
                        send('AI',[(55,pair),(117,'restored'),(537,1)])
                        send('W',[(55,pair),(262,rid),(268,2),(269,0),(270,'1.10003'),(271,'1000000'),(273,'12:00:00.000'),(269,1),(270,'1.10005'),(271,'1000000'),(273,'12:00:00.000')])
                    seen.add(pair)
                    if mode=='drop' and {'EUR/USD','GBP/USD'}<=seen:
                        check(ready.wait(8),'trade evidence not sent')
                        time.sleep(.5)
                        sock.shutdown(socket.SHUT_RDWR);result[sender]='DROPPED';return
                elif t=='U7':
                    check(sender=='MOCK_TRADE' and '1' not in m,'account request')
                    send('U2',[(15,'USD'),(7004,sender),(7005,100),(7006,95),(7007,100)]);seen.add('account')
                elif t=='AF':
                    check(sender=='MOCK_TRADE' and m['585']=='7' and m['584'].startswith('i'),'mass status')
                    # Coalesced messages test TCP frame separation.
                    raw=packet(sender,seq,'U3',[(55,'EUR/USD'),(44,'1.1'),(7004,sender),(7008,-1000)])
                    raw+=packet(sender,seq+1,'8',[(37,'order1'),(17,'exec1'),(150,'I'),(39,2),(55,'EUR/USD'),(54,1),(14,1000),(151,500),(6,'1.1')]);seq+=2
                    sock.sendall(raw);seen.add('inventory');ready.set()
                elif t=='5':
                    send('5');seen.add('logout');break
                else:raise RuntimeError('unexpected client type '+t)
            required={'heartbeat','logout','EUR/USD','GBP/USD'} if sender=='MOCK_FEED' else {'heartbeat','logout','account','inventory'}

            check(required<=seen,'missing events')
            result[sender]='PASS'
    except Exception as e:result[sender]=type(e).__name__+': '+str(e)
    finally:listener.close()

def attempt(work,binary,dictionary,ctx,cert,mode,number):
    remote=[listener(),listener()];local=[listener(),listener()]
    ports=[s.getsockname()[1] for s in local]
    config='foreground = yes\nclient = yes\nsslVersionMin = TLSv1.2\nverifyChain = yes\ncheckHost = localhost\nCAfile = '+str(cert)+'\n'
    for i,s in enumerate(remote):
        config+=f'\n[session{i}]\naccept = 127.0.0.1:{ports[i]}\nconnect = 127.0.0.1:{s.getsockname()[1]}\n'
    cfg=work/f'tunnel{number}.conf';cfg.write_text(config)
    for s in local:s.close()
    result={};requests=[];ready=threading.Event()
    threads=[threading.Thread(target=peer,args=(s,ctx,sender,result,mode,ready,requests),daemon=True) for s,sender in zip(remote,['MOCK_FEED','MOCK_TRADE'])]
    for t in threads:t.start()
    tunnel=subprocess.Popen(['stunnel',str(cfg)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        time.sleep(.5);check(tunnel.poll() is None,'TLS tunnel startup')
        conf=work/f'client{number}.conf'
        conf.write_text('\n'.join(['READ_ONLY','MOCK_FEED','MOCK_TRADE','MOCK_SERVER','MOCK_TRADE',dictionary,str(work/'store'),' '.join(map(str,ports)),'3','EUR/USD GBP/USD'])+'\n')
        p,consumer,clean=run(binary,conf)
        if mode in ('drop','normal'):
            check(clean,'event cycle did not close')
            ends=consumer.ends
            check(len(ends)==2 and len(consumer.quotes)==5 and len(consumer.trade_events)==3,'event counts')
            epoch=consumer.quotes[0].epoch
            archived=[x for x in accepted(work/'store') if x.epoch==epoch]
            check(archived==consumer.quotes,'pipe/journal discrepancy')
            check(not consumer.exposures and not consumer.account_seen and not consumer.o.streams,'EOF stale state')
            with sqlite3.connect(work/'store'/'events.sqlite') as db:
                check(len(consumer.status_events)==4,'status events')
                for ep,seq,symbol,status,receipt in consumer.status_events:
                    raw=db.execute('SELECT payload FROM events WHERE epoch=? AND seq=?',(ep,seq)).fetchone()[0]
                    f,_=unpack(raw);check((f[55],f[537])==(symbol,status),'status parity')
                check([x[3] for x in consumer.status_events if x[2]=='EUR/USD']==['1','2','1'],'status transitions')
                check(not consumer.status and not consumer.books,'stale status')
                check(all(x.bid!=120000000 for x in consumer.quotes),'restricted quote leaked')
                print('FIX_STATUS_JOURNAL_PARITY_PASS 4')
                for ep,seq,kind,obj in consumer.trade_events:
                    raw=db.execute('SELECT payload FROM events WHERE epoch=? AND seq=?',(ep,seq)).fetchone()[0]
                    f,_=unpack(raw);fixed=lambda n:int(Decimal(f[n])*100000000)
                    if kind=='U2':check(isinstance(obj,Account) and (obj.currency,obj.equity,obj.margin,obj.leverage)==(f[15],fixed(7007),fixed(7006),int(f[7005])),'account parity')
                    elif kind=='U3':check(isinstance(obj,Exposure) and (obj.amount,obj.price)==(fixed(7008),fixed(44)),'exposure parity')
                    elif kind=='ER':check(isinstance(obj,Order) and (obj.order,obj.execution,obj.pair,obj.status,obj.side,obj.cumulative,obj.leaves,obj.average)==(f[37].encode().hex(),f[17].encode().hex(),f[55],f[39],f[54],fixed(14),fixed(151),fixed(6)) and obj.state=='PARTIAL','execution parity')
                    else:raise RuntimeError('trade event')
            snap=consumer.final_fixture_observation
            check(snap is not None,'pre-end fixture snapshot')
            expected=dict(kind='R153_SYNTHETIC_EXPECTATION1',feed_epoch=epoch,trade_epoch=next(x[0] for x in consumer.trade_events if x[2]=='U2'),
                account=dict(currency='USD',equity=10000000000,margin=9500000000,leverage=100),
                exposures={'EUR/USD':dict(amount=-100000000000,price=110000000)},
                orders={'order1'.encode().hex():dict(pair='EUR/USD',status='2',side='1',cumulative=100000000000,leaves=50000000000,average=110000000,retry='-',state='PARTIAL')},
                instrument_status={'EUR/USD':dict(status='1'),'GBP/USD':dict(status='1')},execution_enabled=False)
            compared=compare_fixture(snap,expected)
            check(compared['fixture_match'] and not compared['inventory_complete'] and not compared['execution_enabled'],'fixture inventory comparison '+str(compared['differences']))
            print('FIX_SYNTHETIC_INVENTORY_PARITY_PASS')
            print('IPC_PORTFOLIO_JOURNAL_PARITY_PASS 3')
            print('IPC_JOURNAL_PARITY_PASS',epoch,len(archived))
        else:
            check(p.returncode==2,'failed cycle must hold')
        for t in threads:t.join(5)
        print('ATTEMPT',number,mode,'EXIT',p.returncode);print(p.stdout.strip());print(p.stderr.strip());print('PEERS',result)
        return p,requests,result
    finally:
        tunnel.terminate()
        try:tunnel.wait(5)
        except subprocess.TimeoutExpired:tunnel.kill();tunnel.wait()

def main():
    check(len(sys.argv)==4,'binary dictionary seed_fixture')
    binary,dictionary,seed=map(lambda x:str(Path(x).resolve()),sys.argv[1:])
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix='r143-recovery-') as name:
        work=Path(name);cert=work/'cert.pem';key=work/'key.pem'
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost','-keyout',str(key),'-out',str(cert)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.minimum_version=ssl.TLSVersion.TLSv1_2;ctx.load_cert_chain(cert,key)
        (work/'store').mkdir()
        waits=[]
        def wait_fixture(seconds):waits.append(seconds);time.sleep(.2)
        results=run_recovery(lambda number:attempt(work,binary,dictionary,ctx,cert,'drop' if number==1 else 'normal',number),2,wait_fixture)
        check(len(results)==2 and waits==[30],'bounded recovery controller')
        first,ids1,peers1=results[0];second,ids2,peers=results[1]
        check(peers1.get('MOCK_FEED')=='DROPPED','drop verified')
        check(retry_allowed(first.returncode,first.stdout,1,2),'retry not qualified')
        check(second.returncode==0 and peers=={'MOCK_FEED':'PASS','MOCK_TRADE':'PASS'},'recovery failed')
        check(len(ids1)==len(ids2)==2 and not set(ids1)&set(ids2),'old subscription identity reused')
        check('PRICE_CHANGES 2' in second.stdout and 'OBSERVATIONS 5' in second.stdout,'fresh observations')
        with sqlite3.connect(work/'store'/'events.sqlite') as db:
            rows=db.execute('SELECT e.id,e.channel,x.reason FROM epochs e LEFT JOIN epoch_end x ON e.id=x.epoch ORDER BY e.id').fetchall()
            check(len(rows)==4 and all(r[2] is not None for r in rows),'durable epoch endings')
            check(sum(r[2]=='TRANSPORT_LOST' for r in rows)==1 and sum(r[2]=='PEER_TEARDOWN' for r in rows)==1 and sum(r[2]=='CONTROLLED' for r in rows)==2,'loss lifecycle')
            check(db.execute('SELECT COUNT(*) FROM accepted_books').fetchone()==(10,),'snapshot archive')
            check(db.execute('SELECT COUNT(*) FROM intents').fetchone()==(0,),'no mutations')
            print('DURABLE_EPOCHS',rows)
        print('FIX_ACTUAL_MOCK_TRANSPORT_LOSS_RECOVERY_PASS')
        print('FIX_NEW_REQUEST_IDS_AND_FRESH_STATE_PASS')
        third,_,peers=attempt(work,binary,dictionary,ctx,cert,'reject',3)
        check(peers.get('MOCK_FEED')=='REJECTED' and third.returncode==2 and not retry_allowed(third.returncode,third.stdout,1,2),'reject retry forbidden')
        print('FIX_LOGON_REJECTION_NO_RETRY_PASS')
        subprocess.run([seed,str(work/'store')],check=True)
        fourth,_,peers=attempt(work,binary,dictionary,ctx,cert,'drop',4)
        check(peers.get('MOCK_FEED')=='DROPPED' and fourth.returncode==2 and 'UNRESOLVED 1' in fourth.stdout and not retry_allowed(fourth.returncode,fourth.stdout,1,2),'unresolved retry forbidden')
        with sqlite3.connect(work/'store'/'events.sqlite') as db:
            check(db.execute('SELECT COUNT(*) FROM intents').fetchone()==(1,) and db.execute('SELECT COUNT(*) FROM receipts').fetchone()==(0,),'intent preserved')
        print('FIX_UNRESOLVED_INTENT_NO_RETRY_PASS')
if __name__=='__main__':main()

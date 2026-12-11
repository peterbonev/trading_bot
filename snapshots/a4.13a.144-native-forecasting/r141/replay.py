"""Offline inspection of normalized FIX evidence. Never restores executable/online state."""
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys
import re
from decimal import Decimal

MAX_FIELD=256
def unpack(payload):
    if not isinstance(payload,str) or len(payload)>65536:raise ValueError("payload")
    # C++ records byte lengths, not Python codepoint lengths.
    p=payload.encode('utf-8');i=0;fields={};groups=[];current=fields
    while i<len(p):
        if p[i:i+1]==b'[':
            if current is not fields:raise ValueError("nested group")
            current={};i+=1;continue
        if p[i:i+1]==b']':
            if current is fields:raise ValueError("group close")
            groups.append(current);current=fields;i+=1;continue
        m=re.match(rb'([1-9][0-9]{0,5})=([0-9]{1,3}):',p[i:])
        if not m:raise ValueError("field encoding")
        tag,n=map(int,m.groups());i+=m.end()
        if n>MAX_FIELD or i+n>=len(p) or p[i+n:i+n+1]!=b';' or tag in current:raise ValueError("field bounds")
        current[tag]=p[i:i+n].decode('utf-8');i+=n+1
    if current is not fields:raise ValueError("open group")
    return fields,groups

def inspect(root):
    root=Path(root);st=root.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:raise ValueError("private directory")
    file=root/'events.sqlite';st=file.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_nlink!=1:raise ValueError("private file")
    db=sqlite3.connect(file.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        db.execute('BEGIN')
        if db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:raise ValueError('integrity')
        latest=dict(db.execute('SELECT channel,MAX(id) FROM epochs GROUP BY channel'))
        result={'online':False,'reconciled':False,'execution_enabled':False,'evidence_only':True,'latest_epochs':latest,'account':None,'exposures':{},'orders':{},'books':{},'instrument_status':{},'unresolved':[],'observed_events':0}
        for channel,epoch in latest.items():
            for seq,kind,raw in db.execute('SELECT seq,kind,payload FROM events WHERE epoch=? ORDER BY seq',(epoch,)):
                f,groups=unpack(raw)
                if f.get(35)!=kind or f.get(34)!=str(seq):raise ValueError('metadata mismatch')
                result['observed_events']+=1
                if channel=='F' and kind=='AI':
                    result['instrument_status'][f[55]]=f[537]
                    if f[537]!='1':result['books'].pop(f[55],None)
                elif channel=='F' and kind=='W':
                    if result['instrument_status'].get(f[55])=='2':continue
                    bids=[x for x in groups if x[269]=='0'];asks=[x for x in groups if x[269]=='1']
                    if not bids or not asks:raise ValueError('book sides')
                    b=max(bids,key=lambda x:Decimal(x[270]));a=min(asks,key=lambda x:Decimal(x[270]))
                    result['books'][f[55]]={'bid':b[270],'ask':a[270],'sequence':seq,'sending_time':f[52]}
                elif channel=='T' and kind=='U2':result['account']={'currency':f[15],'equity':f[7007],'usable_margin':f[7006],'leverage':f[7005]}
                elif channel=='T' and kind=='U3':result['exposures'][f[55]]={'amount':f[7008],'price':f[44]}
                elif channel=='T' and kind=='8':
                    result['orders'][f[37]]={'symbol':f[55],'status':f[39],'cumulative':f[14],'leaves':f[151],'execution_id':f[17]}
        result['unresolved']=[x[0] for x in db.execute('SELECT i.id FROM intents i LEFT JOIN receipts r ON i.id=r.id WHERE r.id IS NULL ORDER BY i.id')]
        return result
    finally:db.close()

if __name__=='__main__':
    if len(sys.argv)!=2:sys.exit(2)
    try:print(json.dumps(inspect(sys.argv[1]),sort_keys=True))
    except (OSError,ValueError,sqlite3.Error,KeyError):print('FIX_REPLAY_HOLD',file=sys.stderr);sys.exit(2)

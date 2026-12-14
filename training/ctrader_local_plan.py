"""Local cTrader history preflight and explicit demo acquisition entry point."""
import argparse
import hashlib
import json
import os
import time
from pathlib import Path
from ctrader_historical_sides import scope, requests, need, pos, HOUR, MINUTE
from ctrader_readonly_collector import connect_demo, collect
from ctrader_capture_review import verify


def preflight(path,trusted_sha256):
    path=Path(path).resolve();raw=path.read_bytes()
    need(hashlib.sha256(raw).hexdigest()==trusted_sha256,'trusted plan digest')
    p=json.loads(raw)
    need(p['schema']=='TBCTRADERLOCALPLAN01' and p['environment']=='demo' and p['terms_reviewed'] is True,'demo plan/terms')
    i=scope(p['broker'],'demo',p['account_alias'],p['symbol'],p['symbol_id'],p['digits'])
    need(all(type(p[k]) is str and p[k].strip() for k in ('broker_title','wire_symbol')),'broker/symbol mapping')
    def artifact(ref):
        q=Path(ref['path']);x=path.parent/q
        need(not q.is_absolute() and '..' not in q.parts and x.resolve().is_relative_to(path.parent) and
             x.is_file() and not x.is_symlink() and 0<x.stat().st_size<=16*1024*1024,'evidence path')
        b=x.read_bytes();need(hashlib.sha256(b).hexdigest()==ref['sha256'],'evidence digest');return b
    cal=json.loads(artifact(p['calendar']));artifact(p['calendar_evidence']);artifact(p['identity_evidence'])
    a,b=p['start_ms'],p['end_ms'];budget=p['budget']
    need(pos(a) and pos(b) and a%HOUR==b%HOUR==0 and 0<b-a<=366*24*HOUR and
         b<=time.time_ns()//1000000 and type(budget) is int and 0<budget<=20000,'history bounds')
    need(set(cal)=={'identity','start','end','sessions'} and pos(cal['identity']) and
         cal['start']==a//MINUTE and cal['end']==b//MINUTE and bool(cal['sessions']),'calendar bounds')
    last=cal['start'];expected=0
    for lo,hi in cal['sessions']:
        need(type(lo) is int and type(hi) is int and last<=lo<hi<=cal['end'] and
             (last==cal['start'] or last<lo),'calendar chronology')
        expected+=max(0,hi//60-(lo+59)//60);last=hi
    n=len(list(requests(i,a,b)))
    need(expected>=101 and n<=budget,'insufficient H1 or request budget')
    return p,i,cal,dict(status='PREFLIGHT_ONLY',minimum_requests=n,expected_full_h1=expected,training_qualified=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--trusted-sha256',required=True)
    parser.add_argument('--output',type=Path);parser.add_argument('--acquire',action='store_true')
    a=parser.parse_args();p,i,cal,report=preflight(a.plan,a.trusted_sha256)
    if not a.acquire:
        print(json.dumps(report,sort_keys=True));return 0
    need(a.output is not None and not a.output.exists() and a.output.parent.is_dir(),'new local capture directory')
    account=int(os.environ['CTRADER_ACCOUNT_ID']);need(pos(account),'local account')
    credentials=[os.environ[k] for k in ('CTRADER_CLIENT_ID','CTRADER_CLIENT_SECRET','CTRADER_ACCESS_TOKEN')]
    c=connect_demo()
    try:
        c.authenticate(i,account,*credentials,p['broker_title'],p['wire_symbol'])
        collect(c,cal,p['start_ms'],p['end_ms'],p['budget'],a.output)
    finally:
        if not c.dead:c.close()
    review=verify(a.output,account)
    print(json.dumps(dict(status=review['report']['status'],paired_h1=review['report']['paired_h1'],training_qualified=False),sort_keys=True))
    return 0 if review['report']['status']=='SIDE_DIAGNOSTIC_PASS_BBO_HOLD' else 2


if __name__=='__main__':raise SystemExit(main())

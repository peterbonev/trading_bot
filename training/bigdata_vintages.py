"""Append-only local Bigdata economic-calendar capture; never fetch or backdate."""
import hashlib
import json
from pathlib import Path
from external_research_feeds import macro_snapshot,asof_macro,utc_ms,need,COUNTRIES

def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8')

def digest(x):
    return hashlib.sha256(canonical(x)).hexdigest()

def capture(root,payload,observed_at,source_id,request_id,previous=None):
    """One immutable export from the structured plugin response.
    Caller must record actual observation time, never original release time.
    No source authentication or historical vintage certification is implied.
    """
    now=utc_ms(observed_at)
    need(type(request_id) is str and request_id.strip(),'request identity')
    need(type(payload) is dict and type(payload.get('events')) is list and
         not payload.get('withheld_data'),'complete entitled response required')
    rows=[macro_snapshot(e,observed_at,source_id) for e in payload['events']]
    asof_macro(rows,now+1)
    if previous is not None:
        old=load(root,previous)
        need(old['source_id']==source_id and old['observed_ms']<now,'capture chronology')
    obj=dict(schema='TBBIGDATAVINTAGE01',source_id=source_id,request_id=request_id,
             observed_at=observed_at,observed_ms=now,previous=previous,
             payload_sha256=digest(payload),payload=payload,rows=rows)
    pin=digest(obj)
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    with (root/(pin+'.json')).open('xb') as f:f.write(canonical(obj))
    return pin

def load(root,pin):
    need(type(pin) is str and len(pin)==64 and all(c in '0123456789abcdef' for c in pin),'capture pin')
    raw=(Path(root)/(pin+'.json')).read_bytes()
    need(hashlib.sha256(raw).hexdigest()==pin,'capture hash')
    x=json.loads(raw)
    need(x['schema']=='TBBIGDATAVINTAGE01' and utc_ms(x['observed_at'])==x['observed_ms'] and
         digest(x['payload'])==x['payload_sha256'] and not x['payload'].get('withheld_data'),'capture integrity')
    rows=[macro_snapshot(e,x['observed_at'],x['source_id']) for e in x['payload']['events']]
    need(rows==x['rows'],'capture derivation')
    asof_macro(rows,x['observed_ms']+1)
    return x

def history(root,head,decision_ms):
    """Pin the selected head externally; return only known versions before decision.
    A later snapshot of a prior release cannot leak into historical decisions.
    """
    seen=set();rows=[];last=None;source=None
    while head is not None:
        need(head not in seen,'capture cycle');seen.add(head)
        x=load(root,head)
        need(last is None or x['observed_ms']<last,'chain chronology')
        need(source is None or x['source_id']==source,'mixed source chain')
        source=x['source_id'];last=x['observed_ms'];head=x['previous']
        if last<decision_ms:rows.extend(x['rows'])
    return asof_macro(rows,decision_ms)

def event_context(rows,decision_ms,window_ms):
    """Research features only, outside frozen NN ABI. No trading signal."""
    need(type(window_ms) is int and window_ms>0,'window')
    known=asof_macro(rows,decision_ms)
    upcoming=[r for r in known if r['impact']>=2 and decision_ms<=r['event_ms']<decision_ms+window_ms]
    released=[r for r in known if r['impact']>=2 and decision_ms-window_ms<=r['event_ms']<decision_ms and r['actual'] is not None]
    return dict(upcoming_count=len(upcoming),released_count=len(released),
                next_event_ms=min((r['event_ms'] for r in upcoming),default=None),
                coverage_known=bool(known),surprises=[dict(country=r['country'],name=r['name'],
                value=r['surprise'],unit=r['surprise_unit']) for r in released if r['surprise'] is not None],
                training_qualified=False)

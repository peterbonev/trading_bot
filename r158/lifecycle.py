"""Offline mock journal quantity reconciliation; never grants execution."""
from contextlib import closing
import sqlite3
from r141.replay import unpack
from r155.handoff import digest, integer, require, SYMBOLS
from r157.admission import lease, reader, fixed, BINDING

TERMINAL = {'FILLED','CANCELED','REJECTED'}
MAX = 10000


def amount(s):
    return integer(fixed(s),0)


def identity(s):
    require(isinstance(s,str) and 0<len(s.encode('utf-8'))<=64,'ORDER_IDENTITY')
    return s


def replay(db):
    require(db.execute("SELECT v FROM meta WHERE k='binding'").fetchall()==[(BINDING,)],'MOCK_BINDING')
    require(db.execute('PRAGMA foreign_key_check').fetchone() is None,'JOURNAL_REFERENCES')
    epochs=db.execute("SELECT e.id,z.reason FROM epochs e LEFT JOIN epoch_end z ON z.epoch=e.id WHERE e.channel='T' ORDER BY e.id").fetchmany(MAX+1)
    require(0<len(epochs)<=MAX,'TRADE_EPOCHS')
    require(all(end in ('CONTROLLED','TRANSPORT_LOST','PEER_TEARDOWN') for _,end in epochs),'EPOCH_UNQUALIFIED')
    unresolved=db.execute('SELECT COUNT(*) FROM intents i LEFT JOIN receipts r ON i.id=r.id WHERE r.id IS NULL').fetchone()[0]
    seen={};orders={};previous=None;last_account=None;records=[];duplicates=fills=0;total=0
    for ep,end in epochs:
        require(all(o['state'] in TERMINAL for o in orders.values()),'ACTIVE_ORDER_ACROSS_EPOCH')
        expected={};observed={};dirty=set();account=None;account_seq=last_fill_seq=0
        rows=db.execute('SELECT seq,kind,payload FROM events WHERE epoch=? ORDER BY seq',(ep,)).fetchmany(MAX-total+1)
        total+=len(rows);require(rows and total<=MAX,'EVENT_CAPACITY')
        for seq,kind,raw in rows:
            integer(seq,1);f,g=unpack(raw)
            require(not g and f.get(35)==kind and f.get(34)==str(seq),'JOURNAL_METADATA')
            records.append([ep,seq,kind,raw])
            if kind=='U2':
                require(f[7004]=='MOCK_TRADE' and f[15]=='USD','ACCOUNT_IDENTITY')
                account=dict(equity=amount(f[7007]),usable_margin=amount(f[7006]),leverage=integer(fixed(f[7005],0),1))
                account_seq=seq
            elif kind=='U3':
                p=f[55];require(f[7004]=='MOCK_TRADE' and p in SYMBOLS,'EXPOSURE_IDENTITY')
                q=fixed(f[7008]);price=amount(f[44]);require(q==0 or price>0,'EXPOSURE_PRICE')
                if p in expected:require(q==expected[p],'EXPOSURE_MISMATCH')
                else:
                    if previous is not None and p in previous:require(q==previous[p]['amount'],'RECOVERY_BASELINE_CHANGED')
                    expected[p]=q
                observed[p]=dict(amount=q,price=price,sequence=seq);dirty.discard(p)
            elif kind=='8':
                oid=identity(f[37]);eid=identity(f[17]);p=f[55];side=f[54];status=f[39]
                require(p in SYMBOLS and f[150]=='I' and side in ('1','2','7'),'ORDER_EVIDENCE')
                # Exclude session header fields, retain all application evidence (including fees).
                signature={str(k):v for k,v in f.items() if k not in (35,34,52,43,122)}
                if eid in seen:
                    require(seen[eid]==signature,'EXECUTION_COLLISION');duplicates+=1;continue
                require(f.get(43,'N')=='N','UNQUALIFIED_REPLAY')
                require(p in expected,'EXPOSURE_BASELINE_UNKNOWN')
                cumulative=amount(f[14]);leaves=amount(f[151]);avg=amount(f[6]);retry=f.get(912,'-')
                require(retry in ('-','Y','N'),'RETRY_FLAG')
                if status=='2':
                    require(cumulative>0 and avg>0 and side in ('1','2'),'FILL_EVIDENCE');state='PARTIAL' if leaves else 'FILLED'
                elif status in ('A','B'):
                    require(side in ('1','2') and leaves>0,'PENDING_EVIDENCE');state='PENDING' if status=='A' else 'EXECUTING'
                elif status in ('4','8'):
                    require(leaves==0 and retry!='N','TERMINAL_UNCERTAIN');state='CANCELED' if status=='4' else 'REJECTED'
                else:raise ValueError('ORDER_STATUS')
                old=orders.get(oid)
                if old is None:
                    # No inference from a first-seen historical fill or terminal report.
                    require(state in ('PENDING','EXECUTING') and cumulative==0,'ORDER_BASELINE_UNKNOWN')
                    require(38 in f,'ORDER_QUANTITY_UNKNOWN');qty=amount(f[38]);require(qty>0 and leaves==qty,'QUANTITY_CONSERVATION')
                    prior=0;direction=side
                else:
                    require(old['epoch']==ep and old['state'] not in TERMINAL and old['symbol']==p,'ORDER_TRANSITION')
                    require(side==old['side'] or (side=='7' and state in ('CANCELED','REJECTED')),'ORDER_SIDE')
                    qty=old['quantity'];prior=old['cumulative'];direction=old['side']
                    if 38 in f:require(amount(f[38])==qty,'ORDER_QUANTITY_CHANGED')
                    require(cumulative>=prior,'CUMULATIVE_REGRESSION')
                    require(not (prior and state in ('PENDING','EXECUTING')),'ORDER_STATE_REGRESSION')
                require(cumulative<=qty and leaves<=qty-cumulative,'QUANTITY_CONSERVATION')
                if state not in TERMINAL or state=='FILLED':require(cumulative+leaves==qty,'QUANTITY_CONSERVATION')
                delta=cumulative-prior
                if not delta and prior>0:require(avg==old['average'],'AVERAGE_CHANGED_WITHOUT_FILL')
                if delta:
                    require(status=='2','UNQUALIFIED_FILL_DELTA')
                    before=expected[p];after=integer(before+(delta if direction=='1' else -delta),-(2**63-1))
                    require(not (before and after and (before>0)!=(after>0)),'REVERSAL_UNQUALIFIED')
                    expected[p]=after;dirty.add(p);fills+=1;last_fill_seq=seq
                orders[oid]=dict(epoch=ep,symbol=p,side=direction,quantity=qty,cumulative=cumulative,leaves=leaves,average=avg,state=state)
                seen[eid]=signature
            else:raise ValueError('TRADE_EVENT_UNQUALIFIED')
        require(not dirty,'EXPOSURE_CONFIRMATION_MISSING')
        require(observed and account is not None and account_seq>last_fill_seq,'ACCOUNT_OR_EXPOSURE_CONFIRMATION_MISSING')
        if previous is not None:require(set(previous)<=set(observed),'RECOVERY_BASELINE_MISSING')
        previous=observed;last_account=account
    active=sorted(k for k,v in orders.items() if v['state'] not in TERMINAL)
    blockers=['INVENTORY_UNQUALIFIED','BROKER_PROTECTION_UNQUALIFIED','BROKER_ACCOUNTING_UNQUALIFIED']
    if active:blockers.append('ACTIVE_ORDERS')
    if unresolved:blockers.append('UNRESOLVED_COMMANDS')
    if any(v['amount'] for v in previous.values()):blockers.append('NONZERO_EXPOSURE_UNQUALIFIED')
    return dict(kind='R158_QUANTITY_RECONCILIATION1',quantity_checks_pass=True,trade_epochs=len(epochs),
        fill_deltas=fills,duplicate_reports=duplicates,observed_positions=previous,observed_account=last_account,
        active_orders=active,unresolved=unresolved,realized_pnl=None,commission=None,margin_released=None,
        evidence_sha256=digest([epochs,records,unresolved]),blockers=blockers,inventory_complete=False,
        replay_only=True,execution_enabled=False,admission='HOLD')


def inspect(root):
    try:
        with lease(root) as p, closing(reader(p,'events.sqlite')) as db:return replay(db)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,sqlite3.Error,OverflowError) as e:
        return dict(kind='R158_QUANTITY_RECONCILIATION1',quantity_checks_pass=False,reason=str(e) if isinstance(e,ValueError) else type(e).__name__,
                    observed_positions=None,observed_account=None,realized_pnl=None,commission=None,margin_released=None,
                    inventory_complete=False,replay_only=True,execution_enabled=False,admission='HOLD')

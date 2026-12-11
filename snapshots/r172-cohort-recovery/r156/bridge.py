"""Offline R155 -> R145 diagnostic bridge. Never accepts an externally prepared frame."""
import subprocess
from pathlib import Path
from r155.handoff import prepare, digest, integer

FIELDS = ('symbol','sleeve','feed_epoch','trade_epoch','feed_sequence','trade_sequence','sequence',
          'bid','ask','receipt_ms','now_ms','equity','margin','leverage','account_receipt',
          'stop','target','factor_bp','cap','unresolved','quote_age','account_age','signal_ms','quote_ms')


def evaluate(snapshot, decision, *, binary, now, cap, unresolved):
    out=dict(kind='R156_DIAGNOSTIC1',admission='HOLD',execution_enabled=False,
             inventory_complete=False,math_pass=False,quantity=0)
    handoff=prepare(snapshot,decision,now=now,cap=cap,unresolved=unresolved)
    if not handoff['input_ready']:
        return dict(out,reason=handoff['reason'])
    x=handoff['risk_input']
    out['input_sha256']=handoff['input_sha256']
    try:
        path=Path(binary).resolve(strict=True)
        wire='R156_FIXTURE_ONLY '+' '.join(str(x[k]) for k in FIELDS)+'\n'
        run=subprocess.run([str(path)],input=wire,text=True,capture_output=True,timeout=5,check=False)
        f=run.stdout.split()
        if run.returncode!=0 or len(f)!=9 or f[0]!='R156_DIAGNOSTIC' or f[-2:]!=['HOLD','false']:
            raise ValueError('NATIVE_DIAGNOSTIC_REJECTED')
        if any(not v.isascii() or not v.isdecimal() or len(v)>19 for v in f[1:7]):
            raise ValueError('NATIVE_INTEGER_CONTRACT')
        base,qty,passed,loss,gross,margin=map(lambda v:integer(int(v)),f[1:7])
        if base>cap or qty>base*x['factor_bp']//10000 or passed not in (0,1) or bool(qty)!=bool(passed):
            raise ValueError('NATIVE_RESULT_CONTRACT')
        if (not passed and any((qty,loss,gross,margin))) or (passed and not all((loss,gross,margin))):
            raise ValueError('NATIVE_RESULT_VALUES')
        out.update(base_quantity=base,quantity=qty,math_pass=bool(passed),planned_loss=loss,
                   gross_usd=gross,additional_margin=margin,reason='FIXTURE_MATH_ONLY' if passed else 'FIXTURE_RISK_VETO')
        out['result_sha256']=digest(out)
        return out
    except (OSError,ValueError,subprocess.SubprocessError):
        return dict(out,reason='NATIVE_DIAGNOSTIC_HOLD')

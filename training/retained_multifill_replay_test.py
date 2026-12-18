"""Actual native exporter integration with real stores, synthetic market events."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from external_execution_head import Session
from combined_execution_journal import proposed
from multifill_replay_review_test import Fixture, S
from multifill_replay_review import sha
from review_evidence_store import pin
from retained_artifact_roster import Store, canonical, digest
from retained_multifill_replay import prepare, retain, verify
from retention_pin_authority import Authority, Floor, record, signing_bytes
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, PublicFormat, NoEncryption


def fixture_authority(root, session, rp, review, *, enroll=False):
    # Synthetic test authority only. Neither the fixture key nor floor is a deployment trust root.
    key_path = root/'test-authority-key'
    row_path = root/'test-authority-record'
    if enroll:
        key = Ed25519PrivateKey.generate()
        key_path.write_bytes(key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()))
        row_path.write_bytes(canonical(record(session.store.scope, session.store.committed, 1, review, rp)))
    key = Ed25519PrivateKey.from_private_bytes(key_path.read_bytes())
    raw = row_path.read_bytes()
    row = json.loads(raw)
    public = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    def fetch(scope, challenge, purpose):
        current = json.loads(row_path.read_bytes())
        return current, key.sign(signing_bytes(current, challenge, purpose))
    return Authority(public, digest(public), Floor(row['generation'], digest(raw)), fetch)



def inputs(f):
    return dict(scope=S,mapping=f.mapping,evidence=f.evidence,attribution_request=f.attr,
                corpus=f.corpus,candidate=f.candidate,segment_review=f.seg,request=f.request(),
                config=f.config,executable=f.exe,segment=f.segment,raw=f.raw)


def refuse(fn):
    try: fn()
    except (ValueError,FileNotFoundError): return
    raise AssertionError('unexpected acceptance')


def worker(root, roster_pin, review_pin):
    with Session(root/'journal',root/'head',S) as session, Store(root/'evidence') as store:
        return verify(session,store,roster_pin,review_pin,authority=fixture_authority(root,session,roster_pin,review_pin))


def run(exe):
    exe=Path(exe).resolve(strict=True)
    with tempfile.TemporaryDirectory() as d:
        root=Path(d); f=Fixture(root); (root/'evidence').mkdir()
        segment=root/'native-segment'; receipt=root/'native-receipt'
        f.exe=exe.read_bytes()
        subprocess.run([str(exe),'--export-v2',str(segment),str(receipt),pin(f.candidate),pin(f.corpus),sha(f.config)],check=True,timeout=120)
        assert exe.read_bytes()==f.exe and segment.read_bytes()==f.segment
        f.raw=receipt.read_bytes(); request_pin=pin(f.request()); before=(f.j.read_bytes(),f.h.read_bytes())
        with Session(f.j,f.h,S) as s, Store(root/'evidence') as store:
            roster,rp,members=prepare(s,inputs(f),request_pin)
            assert len(members)==13
            authority=fixture_authority(root,s,rp,request_pin,enroll=True)
            refuse(lambda:retain(s,store,roster,'0'*64,members,request_pin,authority=authority))
            bad=dict(members);bad['result.json']=b'{}'
            refuse(lambda:retain(s,store,roster,rp,bad,request_pin,authority=authority))
            result=retain(s,store,roster,rp,members,request_pin,authority=authority)
            assert result==retain(s,store,roster,rp,members,request_pin,authority=authority)
            assert result['result']['actual']['realized_gross']=='-10'
            assert all(a['exit_sequence']==1004 for a in result['result']['replay']['result'])
            assert not result['order_authorized'] and not result['result']['comparable_net']
            refuse(lambda:verify(s,store,rp,'0'*64,authority=authority))
        segment.unlink();receipt.unlink()
        out=subprocess.check_output([sys.executable,'-B',__file__,'--worker',str(root),rp,request_pin],text=True,timeout=30)
        assert json.loads(out)==result and before==(f.j.read_bytes(),f.h.read_bytes())
        # A later journal checkpoint cannot silently reuse the old retained review.
        with Session(f.j,f.h,S) as s, Store(root/'evidence') as store:
            e=dict(seq=16,order_id=6,kind='INTENT',symbol='EURUSD',side='LONG',quantity='1')
            s.append(e,[],proposed(s.store.scope,s.store.committed,e,[])[0])
            refuse(lambda:verify(s,store,rp,request_pin,authority=authority))
        return dict(roster_sha256=rp,review_sha256=request_pin,member_count=len(members),
                    executable_sha256=sha(f.exe),receipt_sha256=sha(f.raw),segment_sha256=sha(f.segment),
                    result_sha256=digest(canonical(result)),fresh_process=True,adverse_cases=4,
                    actual_gross='-10',simulated_net_bps=result['result']['replay']['result'][0]['net_bps'],
                    real_data=False,order_authorized=False,production_qualified=False)


if __name__=='__main__':
    if len(sys.argv)==5 and sys.argv[1]=='--worker':
        print(json.dumps(worker(Path(sys.argv[2]),sys.argv[3],sys.argv[4]),sort_keys=True))
    else:
        p=argparse.ArgumentParser(description=__doc__);p.add_argument('--native-exe',required=True);a=p.parse_args()
        print(json.dumps(run(a.native_exe),sort_keys=True))

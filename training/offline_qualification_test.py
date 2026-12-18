"""Synthetic only: exercise dynamic native parity and admission contracts."""
import hashlib
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
from dataclasses import asdict,replace

from anonymous_coverage import audit
from calendar_corpus import Calendar
from provider_real_parity import run as m1
from provider_h1_parity import run as h1, reference as href
from provider_ratio_qualification import run as ratios, compare, canonical
from venue_admission import inspect, verify
from venue_training import Scope, campaign

START=28000080
DAY=1440
END=START+120*DAY
CUT1=START+40*DAY
CUT2=START+80*DAY
EMBARGO=240
HORIZON=60


def check_reject(fn):
    try:fn()
    except (ValueError,FileNotFoundError,FileExistsError,KeyError):return
    raise AssertionError('expected rejection')


def main(binaries):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);q=root/'quotes.tbq';cal=root/'calendar.json';report=root/'report.json'
        def write(p,x):p.write_bytes(canonical(x))
        def ref(p):return dict(path=str(p.relative_to(root)),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
        sessions=[(lo+a,lo+b) for lo in (START,CUT1+480,CUT2+480) for a,b in ((0,6000),(6240,15000))]
        cdict=dict(identity=11,start=START,end=END,sessions=sessions);write(cal,cdict)
        count=0
        with q.open('wb') as f:
            f.write(b'TBQSEQ01')
            for a,b in sessions:
                for t in range(a,b):
                    for j,offset in enumerate((0,30000)):
                        p=1.2+.001*math.sin(t*.037+j*.19)+.0001*math.cos(t*.017+j)
                        count+=1;f.write(struct.pack('<QQdd',count,t*60000+offset,p,p+.0001))
        calendar=Calendar(11,START,END,tuple(sessions))
        with q.open('rb') as f:coverage=audit(f,calendar,START,END,60000)
        with q.open('rb') as f:_,expected,pairs=href(f,START,END,sessions,60000)
        assert expected==len(pairs)>101 and coverage['structural_ready']
        corpus=dict(schema='TBPROVIDERCORPUS01',status='STRUCTURAL_PASS',blockers=[],provider='dukascopy',
                    lineage='dukascopy',symbol='EURUSD',price_basis='bid',start=START,end=END,max_gap_ms=60000,
                    calendar_sha256=ref(cal)['sha256'],stream=dict(count=count,stream_sha256=ref(q)['sha256']),coverage=coverage)
        hh=dict(schema='TBH1PAIRED01',provider='dukascopy',symbol='EURUSD',start=START,end=END,calendar_id=11,
                paired_h1=expected,expected_h1=expected,missing_h1=0)
        write(report,dict(schema='TBPROVIDEROFFLINE01',status='DIAGNOSTIC_STREAM_PASS_PROVENANCE_HOLD',
                          blockers=[],training_qualified=False,corpus=corpus,h1=hh))
        native={}
        for name,path in zip(('m1','h1','ratio'),binaries):
            target=root/(name+'-native');shutil.copy2(path,target);native[name]=ref(target)
        mp,hp,rp=root/'m1.json',root/'h1.json',root/'ratios'
        m1(report,cal,q,root/native['m1']['path'],mp)
        h1(report,cal,q,root/native['h1']['path'],hp)
        ratio=ratios(report,cal,q,root/native['ratio']['path'],rp,CUT1,CUT2,EMBARGO,HORIZON)
        assert ratio['feature_dependencies_verified'] and not ratio['training_qualified']
        assert all(x['ready']>0 for x in ratio['whole']) and all(x['rows'] for x in ratio['splits'])
        # Additional missing-open minute test: native observer must reset,
        # not treat the gap as a scheduled closure.
        gapbars=root/'gapbars';gapwire=root/'gapwire';gapcal=root/'gapcal'
        with gapbars.open('wb') as f:
            for t in range(START+1,START+14401):
                if t==START+13201:continue
                p=1.2+.001*math.sin(t*.04)
                f.write(struct.pack('<Qdddd',t,p,p+.0001,p-.0001,p))
        gapcal.write_bytes(struct.pack('<8Q',START,START+14400,11,1,60,50,START,START+14400))
        with gapbars.open('rb') as src,gapwire.open('wb') as dst:
            subprocess.run([root/native['ratio']['path'],gapcal,'bars'],stdin=src,stdout=dst,check=True)
        gapresult=compare(gapbars,gapwire,[(START,START+14400)],11,50,60,HORIZON)
        assert 0<gapresult['ready']<gapresult['probes']
        # Synthetic mock review in temporary directory ONLY. No actual
        # model or trainer is invoked; tests the mechanics of the gate.
        evidence=root/'fixture.txt';evidence.write_text('SYNTHETIC TEST ONLY; not market-maker evidence')
        arch=root/'arch';arch.write_text('fixture architecture')
        cost=root/'cost';cost.write_text('fixture cost')
        objective=root/'objective';objective.write_text('fixture objective')
        generator=root/'generator';generator.write_text('fixture generator')
        scope=Scope('dukascopy','jforex','demo',1,1,ref(arch)['sha256'],'1'*64,'2'*64,
                    '3'*64,'4'*64,ref(cost)['sha256'],ref(objective)['sha256'],CUT1,CUT2)
        identity=dict(venue=scope.venue,feed=scope.feed,execution_profile=scope.execution_profile,source_id=1,
                      entity_id='fixture-entity',upstream_id='fixture-upstream',legal_entity='Synthetic test only',
                      quote_semantics='executable_bid_ask',source_kind='real_archive',reviewer='fixture',
                      identity_reviewed=True,terms_reviewed=True,archive_origin_reviewed=True,
                      independent_quote_origin_reviewed=True,native_build_reviewed=True,labels_replay_reviewed=True,
                      label_generator_sha256=ref(generator)['sha256'],evidence=[ref(evidence)])
        features={};labels={};receipts={}
        for s in ratio['splits']:
            name=s['name'];features[name]=ref(rp/(name+'.bin'));p=root/(name+'-labels.json')
            write(p,dict(schema='TBLABELS01',provider='dukascopy',symbol='EURUSD',split=name,
                         stream_sha256=ref(q)['sha256'],features_sha256=features[name]['sha256'],
                         cost_sha256=scope.cost_sha256,objective_sha256=scope.objective_sha256,
                         generator_sha256=ref(generator)['sha256'],
                         rows=[dict(decision=x['decision'],packet_sha256=x['packet_sha256'],label_end=x['label_end'],
                                    target=0,replay_receipt_sha256=ref(evidence)['sha256']) for x in s['rows']]))
            labels[name]=ref(p);receipts[name]=[ref(evidence)]
        item=dict(artifacts=dict(report=ref(report),calendar=ref(cal),stream=ref(q),m1=ref(mp),h1=ref(hp),ratio=ref(rp/'result.json')),
                  archive_lineage='dukascopy',upstream_id='fixture-upstream',contract_and_origin_evidence=[ref(evidence)],
                  features=features,labels=labels,replay_receipts=receipts)
        approval=dict(schema='TBVENUEADMISSION01',scope=asdict(scope),identity=identity,
                      architecture=ref(arch),cost=ref(cost),objective=ref(objective),label_generator=ref(generator),
                      native_binaries=native,corpora=[item])
        derived,*_=inspect(root,scope,approval);scope=replace(scope,**derived);approval['scope']=asdict(scope)
        ap=root/'approval.json';write(ap,approval);pin=ref(ap)['sha256']
        admission=verify(scope,ap,pin);assert len(admission.train)==len(admission.calibration)==1 and not hasattr(admission,'test')
        called=[]
        def factory(*args):called.append(args);raise AssertionError('must not launch trainer')
        check_reject(lambda:campaign([scope],root/'banks',factory,cycles=1,master_seed=1))
        check_reject(lambda:campaign([scope],root/'banks',factory,cycles=1,master_seed=1,admissions={scope.identity:(ap,'0'*64)}))
        assert not called and not (root/'banks').exists()
        # A re-pinned invalid label must fail on the actual dependency, not
        # merely on its original digest.
        p=root/labels['train']['path'];v=json.loads(p.read_bytes());v['rows'][0]['label_end']+=1
        write(p,v);item['labels']['train']=ref(p);write(ap,approval)
        check_reject(lambda:verify(scope,ap,ref(ap)['sha256']))
        print('Synthetic offline integration PASS:',count,'quotes,',expected,'paired H1;',
              [len(s['rows']) for s in ratio['splits']],'fold-local candidates; no NN training')


if __name__=='__main__':main([Path(x).resolve() for x in sys.argv[1:]])

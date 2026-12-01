"""Read-only inventory of R144 raw/receipt paths and pinned model; never qualifies coverage."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re

MODEL_SHA='13773030cc3d61a980542ebca834ebf4dd576ddc530e771119b12394514f59c9'
START=1785456000000
END=1795824000000
HOUR=3600000
SYMBOLS=('EURUSD','GBPUSD','USDJPY')


def inspect(root,model,dataset,*,start=START,end=END):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',dataset) or type(start) is not int or type(end) is not int or not 0<=start<end<=start+2880*HOUR or start%HOUR or end%HOUR:raise ValueError('WINDOW')
    root=Path(root);model=Path(model);model_hash=None
    if model.is_file() and not model.is_symlink():
        with model.open('rb') as f:model_hash=hashlib.file_digest(f,'sha256').hexdigest()
    runtime=importlib.util.find_spec('onnxruntime') is not None
    summary={}
    for s in SYMBOLS:
        base=root/'dukascopy_public_bi5'/s/dataset
        count=0;raw_only=0;receipt_only=0;first_missing=None
        for t in range(start,end,HOUR):
            stem=f'{t}-{t+HOUR}';raw=base/'raw'/(stem+'.bi5');receipt=base/'receipts'/(stem+'.json')
            a=raw.is_file() and not raw.is_symlink();b=receipt.is_file() and not receipt.is_symlink()
            count+=a and b;raw_only+=a and not b;receipt_only+=b and not a
            if not (a and b) and first_missing is None:first_missing=t
        summary[s]=dict(present_pairs=count,raw_only=raw_only,receipt_only=receipt_only,expected=(end-start)//HOUR,first_missing=first_missing)
    return dict(kind='R165_INPUT_INVENTORY1',model_present=model_hash is not None,model_sha256=model_hash,model_hash_matches=model_hash==MODEL_SHA,
                onnxruntime_installed=runtime,windows=summary,coverage_verified=False,model_inference_run=False,execution_enabled=False,admission='HOLD')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True);p.add_argument('--model',required=True);p.add_argument('--dataset',required=True);a=p.parse_args()
    print(json.dumps(inspect(a.root,a.model,a.dataset),indent=2,sort_keys=True))

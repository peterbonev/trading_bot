import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from train_offline import read_corpus

with tempfile.TemporaryDirectory() as d:
    root = Path(d); corpus = root/'fixture.bin'; out = root/'out'
    with corpus.open('wb') as f:
        for fold in (1, 2, 3):
            begin = fold*240; origin = begin+60
            for inst in range(4):
                for reg in range(3):
                    for side in range(2):
                        mask = 1 if fold != 2 else 0
                        f.write(b'A4CORP01'+struct.pack('<11Qd', fold,begin,begin+120,origin,inst,reg,side,5,mask,2,1,.01))
                        f.write(struct.pack('<474d', *([float(fold)]*474)))
                        if mask:
                            f.write(struct.pack('<Qd', begin-1, float(fold)))
                        f.write(struct.pack('<3Q2d',1,1,origin+5,.01,.1))
                        f.write(struct.pack('<3Q2d',2,1,origin+5,-.01,.1))
    groups, folds = read_corpus(corpus)
    assert all(len(g)==6 for g in groups) and len(folds)==3
    cmd = [sys.executable, str(Path(__file__).with_name('train_offline.py')), str(corpus), str(out), '--train-end','1','--val-end','2','--epochs','2']
    subprocess.run(cmd, check=True)
    m = json.loads((out/'manifest.json').read_text()); assert not m['qualified'] and not m['live_authorized']
    assert all(r['status']=='DEVELOPMENT_ONLY' and r['teacher_targets']==2 for r in m['experts'])
    for p in out.glob('*.dev'):
        b = p.read_bytes(); assert len(b)==315680 and b[:8]==b'A4NNDV01'
        assert struct.unpack_from('<d',b,48)[0]==1.0 # fit fold only
    corpus.write_bytes(corpus.read_bytes()[:-1])
    try:
        read_corpus(corpus)
    except ValueError:
        pass
    else:
        raise AssertionError('truncated corpus accepted')
    print('A162 PASS: all 24 development exports, teacher masks, train-only normalization, truncated input rejection')

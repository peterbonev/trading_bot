"""Offline-only A4CORP01 -> unqualified A4NNDV01 model candidates. CPU PyTorch."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import numpy as np
import torch
from torch import nn

WIDTHS = (1, 1, 1, 1, 1, 10, 10, 9, 4, 5, 1)
DIMS = (541, 64, 32, 32, 16, 8, 2)
HORIZONS = (5, 15, 30, 60)


def read_corpus(path):
    groups = [[] for _ in range(24)]
    last = None
    folds = {}
    with open(path, 'rb') as f:
        def take(fmt):
            size = struct.calcsize(fmt)
            b = f.read(size)
            if len(b) != size:
                raise ValueError('truncated corpus')
            return struct.unpack(fmt, b)
        while magic := f.read(8):
            if magic != b'A4CORP01':
                raise ValueError('magic')
            fold, begin, end, origin, inst, reg, side, horizon, mask, n, label, gain = take('<11Qd')
            if not (0 < fold <= 2**32-1 and 0 < begin < end and begin+60 <= origin <= end-horizon and origin%60 == 0 and inst < 4 and reg < 3 and side < 2 and horizon in HORIZONS and mask < 2048 and 0 < n <= 63 and label < 64 and math.isfinite(gain)):
                raise ValueError('header')
            key = (fold, origin, inst, reg, side, horizon)
            if last is not None and (key <= last or (fold != last[0] and begin <= folds[last[0]][1])):
                raise ValueError('fold/order')
            if folds.setdefault(fold, (begin, end)) != (begin, end):
                raise ValueError('fold bounds')
            last = key
            raw = np.array(take('<474d'), dtype=np.float64)
            if not np.isfinite(raw).all():
                raise ValueError('features')
            teacher = np.zeros(sum(WIDTHS)); present = np.zeros(sum(WIDTHS), dtype=bool)
            offset = 0
            for i, width in enumerate(WIDTHS):
                if mask & (1 << i):
                    fit, = take('<Q')
                    if not 0 < fit < begin:
                        raise ValueError('teacher cutoff')
                    vals = take('<' + str(width) + 'd')
                    if not np.isfinite(vals).all():
                        raise ValueError('teacher value')
                    teacher[offset:offset+width] = vals
                    present[offset:offset+width] = True
                offset += width
            rows = []; best = (0., 0); prev = 0
            for _ in range(n):
                action, eligible, close, net, margin = take('<3Q2d')
                if not (prev < action < 64 and eligible in (0, 1) and np.isfinite([net, margin]).all()):
                    raise ValueError('candidate')
                prev = action
                if not eligible:
                    if close or net or margin:
                        raise ValueError('ineligible outcome')
                    continue
                if not (origin < close <= origin+horizon and 0 <= margin <= .35):
                    raise ValueError('outcome')
                if net > best[0]:
                    best = (net, action)
                x = np.zeros(541); x[:474] = raw; x[474+HORIZONS.index(horizon)] = 1; x[478+action-1] = 1
                rows.append((fold, x, net, action, teacher, present))
            if (gain, label) != best:
                raise ValueError('Argmax label')
            for fold, x, net, action, teacher, present in rows:
                groups[(inst*3+reg)*2+side].append((fold, x, net, float(action == label), teacher, present))
    if not folds:
        raise ValueError('empty corpus')
    return groups, folds


class Student(nn.Module):
    def __init__(self):
        super().__init__()
        self.layers = nn.ModuleList(nn.Linear(a, b) for a, b in zip(DIMS, DIMS[1:]))
        self.teacher = nn.Linear(8, sum(WIDTHS))
        self.argmax = nn.Linear(8, 1)

    def forward(self, x):
        for layer in self.layers[:-1]:
            x = torch.relu(layer(x))
        return self.layers[-1](x), self.teacher(x), self.argmax(x).squeeze(-1)


def arrays(rows, mean, scale):
    x = np.stack([r[1] for r in rows]); x[:, :474] = (x[:, :474]-mean)/scale
    net = np.array([r[2] for r in rows]); rank = np.array([r[3] for r in rows])
    return tuple(torch.from_numpy(a) for a in (x, net, rank, np.stack([r[4] for r in rows]), np.stack([r[5] for r in rows])))


def train_one(rows, expert, folds, train_end, val_end, epochs, out):
    tr = [r for r in rows if r[0] <= train_end]
    va = [r for r in rows if train_end < r[0] <= val_end]
    te = [r for r in rows if r[0] > val_end]
    if not tr or not va or not te or len({r[2] > 0 for r in tr}) < 2:
        return {'expert': expert, 'status': 'INSUFFICIENT', 'counts': [len(tr), len(va), len(te)]}
    raw = np.stack([r[1][:474] for r in tr]); mean = raw.mean(axis=0); scale = raw.std(axis=0); scale[scale < 1e-12] = 1.
    x, y, rank, tv, tm = arrays(tr, mean, scale)
    tcount = tm.sum(0).clamp(min=1); tmean = (tv*tm).sum(0)/tcount
    tscale = torch.sqrt((((tv-tmean)**2)*tm).sum(0)/tcount); tscale[tscale < 1e-12] = 1
    target = (tv-tmean)/tscale
    torch.manual_seed(1000+expert); model = Student().double(); opt = torch.optim.Adam(model.parameters(), lr=.001)
    for _ in range(epochs):
        opt.zero_grad(); p, teacher, ranking = model(x)
        loss = nn.functional.binary_cross_entropy_with_logits(p[:, 0], (y>0).double()) + nn.functional.smooth_l1_loss(p[:, 1], y) + .1*nn.functional.binary_cross_entropy_with_logits(ranking, rank)
        if tm.any():
            loss += .1*nn.functional.mse_loss(teacher[tm], target[tm])
        if not torch.isfinite(loss):
            raise ValueError('nonfinite training loss')
        loss.backward(); opt.step()
    def metrics(data):
        xx, yy, *_ = arrays(data, mean, scale)
        with torch.no_grad():
            p = model(xx)[0]; prob = torch.sigmoid(p[:, 0]); chosen = (prob>=.5)&(p[:, 1]>0)
            return {'rows': len(data), 'brier': float(((prob-(yy>0).double())**2).mean()), 'mae_net': float((p[:, 1]-yy).abs().mean()), 'accepted': int(chosen.sum()), 'accepted_net_sum_diagnostic': float(yy[chosen].sum())}
    weights = np.concatenate([np.column_stack((l.weight.detach().numpy(), l.bias.detach().numpy())).ravel() for l in model.layers])
    if weights.size != 38506 or not np.isfinite(weights).all():
        raise ValueError('weights')
    # Deliberately different magic: never accepted by the native qualified loader.
    payload = struct.pack('<8s5Q', b'A4NNDV01', expert, 1, folds[train_end][1], folds[val_end][1], weights.size) + np.concatenate((mean, scale, weights)).astype('<f8').tobytes()
    file = out / f'expert-{expert:02d}.dev'; file.write_bytes(payload)
    return {'expert': expert, 'status': 'DEVELOPMENT_ONLY', 'sha256': hashlib.sha256(payload).hexdigest(), 'validation': metrics(va), 'holdout': metrics(te), 'train_rows': len(tr), 'teacher_targets': int(tm.sum())}


def main():
    p = argparse.ArgumentParser(); p.add_argument('corpus', type=Path); p.add_argument('output', type=Path); p.add_argument('--train-end', type=int, required=True); p.add_argument('--val-end', type=int, required=True); p.add_argument('--epochs', type=int, default=20); a = p.parse_args()
    if not 1 <= a.epochs <= 10000:
        raise ValueError('epochs')
    with a.corpus.open('rb') as f:
        corpus_digest = hashlib.file_digest(f, 'sha256').hexdigest()
    groups, folds = read_corpus(a.corpus)
    with a.corpus.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != corpus_digest:
            raise ValueError('corpus changed during read')
    if not (a.train_end in folds and a.val_end in folds and a.train_end < a.val_end < max(folds)):
        raise ValueError('chronological split')
    torch.set_num_threads(1); torch.use_deterministic_algorithms(True)
    a.output.mkdir(exist_ok=False)
    results = [train_one(rows, i, folds, a.train_end, a.val_end, a.epochs, a.output) for i, rows in enumerate(groups)]
    manifest = {'qualified': False, 'live_authorized': False, 'format': 'A4NNDV01', 'corpus_sha256': corpus_digest, 'train_end_fold': a.train_end, 'val_end_fold': a.val_end, 'epochs': a.epochs, 'experts': results}
    with (a.output/'manifest.json').open('x') as f:
        json.dump(manifest, f, indent=2, allow_nan=False)
    print('A162 development models:', sum(r['status']=='DEVELOPMENT_ONLY' for r in results), '/24; no promotion')


if __name__ == '__main__':
    main()

"""NN.5D synthetic research control; not D/E/F training or market evidence."""
import json
import numpy as np


def corpus(seed, n, signal):
    rng = np.random.default_rng(seed)
    x = rng.uniform(-1, 1, (n, 8, 3))
    b = rng.uniform(-.45, .45, (n, 8))
    negative = rng.random(n) < .20
    b[negative] -= 1.5
    # Interaction deliberately absent from the baseline; no future features.
    mu = b + signal * x[..., 0] * x[..., 1] * (.75 + .25*x[..., 2])
    y = mu + rng.normal(0, .35, b.shape)
    return x, b, y, negative


def fit(x, b, y, seed):
    rng = np.random.default_rng(seed)
    x = x.reshape(-1, 3)
    target = (y-b).reshape(-1)
    w = rng.normal(0, .5, (3, 32)); a = np.zeros(32)
    v = rng.normal(0, .1, 32); c = np.zeros(1)
    params = [w, a, v, c]
    m = [np.zeros_like(p) for p in params]; s = [p.copy() for p in m]
    for t in range(1, 129):
        i = rng.integers(0, len(x), 256)
        z = x[i]; h = np.tanh(z@w+a)
        e = 2*(h@v+c-target[i])/len(i)
        dh = e[:, None]*v*(1-h*h)
        grads = [z.T@dh, dh.sum(0), h.T@e, np.array([e.sum()])]
        for p, g, mm, ss in zip(params, grads, m, s):
            mm *= .9; mm += .1*g; ss *= .999; ss += .001*g*g
            p -= .01*(mm/(1-.9**t))/(np.sqrt(ss/(1-.999**t))+1e-8)
    return lambda x: np.clip(np.tanh(x@w+a)@v+c, -.8, .8)


def decision(score, y, negative):
    # Cost stress is an additional synthetic 0.05 utility per accepted decision.
    score = score-.05; y = y-.05
    i = score.argmax(1); ix = np.arange(len(i)); active = score[ix,i]>0
    payoff = np.where(active, y[ix,i], 0.)
    stats = dict(coverage=float(active.mean()), utility=float(payoff.mean()),
                 positive_fraction=float((payoff[active]>0).mean()) if active.any() else None,
                 negative_only_accepts=int((active & negative).sum()))
    return payoff, stats


def compare(base, candidate):
    delta = candidate-base
    return dict(delta=float(delta.mean()), lcb95=float(delta.mean()-1.96*delta.std(ddof=1)/np.sqrt(len(delta))))


def run(signal, seed):
    x,b,y,_ = corpus(100, 4096, signal)
    predict = fit(x,b,y,seed)
    def evaluate(dataset_seed):
        x,b,y,neg = corpus(dataset_seed, 4096, signal)
        p, bs = decision(b,y,neg); q, rs = decision(b+predict(x),y,neg)
        return dict(baseline=bs, residual=rs, paired=compare(p,q))
    val = evaluate(200)
    gate = val['paired']['lcb95']>0 and val['residual']['negative_only_accepts']==0 and val['residual']['coverage']>=.1
    test = evaluate(300)
    return dict(signal=signal, initialization_seed=seed, validation=val, admitted=gate,
                test=test, deployed_test=test['residual' if gate else 'baseline'])


if __name__ == '__main__':
    results = [run(signal, seed) for signal in (0., .9) for seed in (17, 29)]
    assert all(not r['admitted'] for r in results if r['signal']==0)
    assert all(r['admitted'] and r['test']['paired']['lcb95']>0 for r in results if r['signal']>0)
    assert all(r['deployed_test']['negative_only_accepts']==0 for r in results)
    print(json.dumps(results, indent=2))

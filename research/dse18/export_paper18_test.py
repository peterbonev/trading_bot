"""The native bot must give the research code's forecasts and signals.

Refits the exported model, replays 100 days of Binance 2026 candles in the C
bot and compares. Usage: python export_paper18_test.py <paper_bot> <ratios_bin>
<vol_bin>
"""
import glob
import os
import subprocess
import sys
import tempfile

import numpy as np

import highvol18 as hv
import screen18 as sc

HERE = os.path.dirname(os.path.abspath(__file__))


def main(bot, ratios, vol):
    data = lambda pattern: glob.glob(os.path.join(HERE, "data", pattern))[0]
    news = data("news/*.csv")
    with tempfile.TemporaryDirectory() as out:
        model = os.path.join(out, "model.txt")
        subprocess.run([sys.executable, os.path.join(HERE, "export_paper18.py"), "--news", news, "--ratios-bin", ratios,
                        "--vol-bin", vol, "--train", data("corpus_eurusdt_2025/*.npz"), "--out", model,
                        "--parity-corpus", data("corpus_eurusdt_2026/*.npz"), "--parity-dir", out], check=True)
        signals = os.path.join(out, "c.csv")
        exact = os.path.join(out, "exact.conf")  # the research code carries no minute forward
        with open(exact, "w") as conf:
            conf.write("max_gap_fill_minutes=0\n")
        subprocess.run([bot, "--model", model, "--replay", os.path.join(out, "bars.csv"), "--news", news,
                        "--signals", signals, "--config", exact], check=True)
        c, reference = np.loadtxt(signals, delimiter=","), np.loadtxt(os.path.join(out, "reference.csv"), delimiter=",")
    _, i, j = np.intersect1d(c[:, 0], reference[:, 0], return_indices=True)
    assert len(i) == len(reference) > 10000
    assert np.abs(c[i, 1] - reference[j, 1]).max() < 1e-8
    z = np.load(data("corpus_eurusdt_2026/*.npz"))
    origin = c[:, 0].astype(np.int64)
    keep = z["bar_t"] <= origin[-1]
    frames = {m: sc.signals(z["bar_t"][keep], z["bar_ohlc"][keep], origin, m) for m in (5, 60, 240)}
    trend = np.where(frames[60]["ma_cross"] == frames[240]["ma_cross"], frames[60]["ma_cross"], 0)
    assert (trend == c[:, 4]).all() and (frames[5]["band_break"] == c[:, 5]).all()
    average = hv.average_volatility(z["bar_return_bps"][keep], np.searchsorted(z["bar_t"][keep], origin))
    high = np.isfinite(average) & (c[:, 1] >= np.log(1.5 * np.nan_to_num(average) + 0.5))
    assert (high == c[:, 3].astype(bool)).all()
    print("export_paper18_test: ok")


if __name__ == "__main__":
    main(*sys.argv[1:])

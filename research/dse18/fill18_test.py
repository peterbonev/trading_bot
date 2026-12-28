"""Contracts for fill18: only short in-session gaps, flat at the previous close."""
from fill18 import fill


def main():
    bar = (1.0, 1.2, 0.9, 1.1)
    opens = [(100, 200), (300, 400)]
    bars = {t: bar for t in [*range(101, 201), *range(301, 401)]}
    for t in [*range(110, 120), *range(130, 141)]:
        del bars[t]
    out, added = fill(bars, opens)
    assert added == set(range(110, 120))          # 10 filled, 11 left open
    assert all(out[t] == (1.1,) * 4 for t in added)
    assert not set(range(130, 141)) & set(out)
    assert not set(range(201, 301)) & set(out)    # closed market stays closed
    assert all(out[t] == bars[t] for t in bars)
    print("PASS fill18")


if __name__ == "__main__":
    main()

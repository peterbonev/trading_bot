"""Tests for news18.py."""
import numpy as np
import pandas as pd

import news18 as n


def main():
    assert n.number("199K") == 199 and n.number("-1.8%") == -1.8 and n.number("") is None
    assert n.vote("USD", "CPI y/y", "7.5%", "7.2%") == -1
    assert n.vote("EUR", "CPI y/y", "7.5%", "7.2%") == 1
    assert n.vote("USD", "Unemployment Claims", "250K", "230K") == 1
    assert n.vote("USD", "CPI y/y", "7.2%", "7.2%") == 0 and n.vote("USD", "Speaks", "", "") == 0

    calendar = pd.DataFrame({"utc": ["2022-01-03 00:10:00"] * 2, "Currency": ["USD", "EUR"],
                             "Event": ["CPI y/y", "CPI y/y"], "Actual": ["2", "2"], "Forecast": ["1", "1"]})
    events = n.releases(calendar)
    assert list(events.values()) == [0]  # opposite votes cancel

    t = np.datetime64("2022-01-03T00:00:00", "s") + 60 * np.arange(100)
    close = np.full(100, 1.0)
    close[10:] = 1.001  # the release minute jumps 10 bps
    close[20:] = 1.003
    ohlc = np.column_stack([close] * 4)
    real = np.ones(100, bool)
    when = t[10]
    up = n.trades({when: 1}, t, ohlc, real, "surprise", 1, None, 60)
    down = n.trades({when: -1}, t, ohlc, real, "surprise", 1, None, 60)
    # entry is after the jump: only the later 1.001 -> 1.003 counts
    assert abs(up[0, 0] - 1e4 * 0.002 / 1.001) < 1e-9 and abs(up[0, 0] + down[0, 0]) < 1e-9
    assert n.trades({when: -1}, t, ohlc, real, "first_move", 1, None, 60)[0, 0] == up[0, 0]
    assert len(n.trades({when: -1}, t, ohlc, real, "agree", 1, None, 60)) == 0
    real[10] = False
    assert len(n.trades({when: 1}, t, ohlc, real, "surprise", 1, None, 60)) == 0  # filled minute
    print("news18_test: ok")


if __name__ == "__main__":
    main()

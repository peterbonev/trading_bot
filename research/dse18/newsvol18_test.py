"""Tests for newsvol18.py."""
import numpy as np
import pandas as pd

import newsvol18 as n


def main():
    calendar = pd.DataFrame({"utc": ["1970-01-01 01:40:00", "1970-01-01 03:00:00"], "Currency": ["USD", "EUR"],
                             "Event": ["CPI y/y", "German Flash Services PMI"]})
    times = n.schedule(calendar)
    assert list(times["all"]) == [100, 180] and list(times["major"]) == [100]
    x = n.inputs(times, np.array([40, 41, 100, 101]))
    assert list(x[:, 0]) == [0, 1, 1, 0]  # the hour is [origin, origin + 60)
    assert list(x[:, 1]) == [0, 0, 0, 0] and list(x[:, 2]) == [0, 1, 1, 0]
    assert x[2, 4] == 0 and x[3, 4] == np.log1p(79)
    print("newsvol18_test: ok")


if __name__ == "__main__":
    main()

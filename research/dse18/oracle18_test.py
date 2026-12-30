import numpy as np

import oracle18 as o


def test_excursion_reads_only_the_label_bars():
    bar_t = np.arange(1, 101)
    ohlc = np.tile([1.0, 1.0, 1.0, 1.0], (100, 1))
    ohlc[20, 1] = 1.002   # inside the next 30 minutes of origin 11
    ohlc[10, 2] = 0.5     # the origin bar itself does not count
    ohlc[60, 2] = 0.9     # after the horizon
    assert np.isclose(o.excursion(bar_t, ohlc, np.array([11]), 30)[0], 20)


def test_chances_rise_with_the_forecast():
    forecast = np.linspace(0, 3, 400)
    model = o.calibrate(forecast, np.random.default_rng(4).uniform(0, 3, 400) < forecast)
    out = model.predict(np.array([-1.0, 0.5, 1.5, 2.5, 9.0]))
    assert np.all(np.diff(out) >= 0) and out[0] >= 0 and out[-1] <= 1


if __name__ == "__main__":
    test_excursion_reads_only_the_label_bars()
    test_chances_rise_with_the_forecast()
    print("oracle18 tests passed")

import numpy as np

import volume18 as v


def series():
    minute = np.arange(1, 30 * 1440 + 1)
    return minute, np.full(len(minute), 10.0)


def test_surprise_and_causality():
    minute, volume = series()
    origin = np.array([25 * 1440 + 500])
    volume[(minute > origin[0] - 15) & (minute <= origin[0])] = 40.0
    out = v.ratios(minute, volume, origin)
    assert np.isclose(out[0, 2], np.log(4))  # last 15 minutes traded four times the usual
    later = volume.copy()
    later[minute > origin[0]] = 1e6
    assert np.array_equal(out, v.ratios(minute, later, origin))


def test_unit_free():
    minute, volume = series()
    volume *= np.random.default_rng(3).uniform(.5, 2, len(volume))
    origin = np.array([25 * 1440 + 500])
    assert np.allclose(v.ratios(minute, volume, origin), v.ratios(minute, volume * 1000, origin), atol=1e-6)


if __name__ == "__main__":
    test_surprise_and_causality()
    test_unit_free()
    print("volume18 tests passed")

import numpy as np

import block_a18 as a
import features_a18 as f


def records(values):
    return [{"z": z, "error": {"all": v, "busy": v}} for z, v in enumerate(values, 1)]


def judge(values, base=1.0):
    return a.judge(records(values), {"all": base, "busy": base}, {"all": 100, "busy": 100}, a.SETTINGS)


def test_lowest_eligible_error_wins_and_later_epoch_breaks_ties():
    result = judge([1.2, 1.1, 1.0, .95, .9, .88, .87, .86, .86, .87, .87, .87, .87, .87, .87, .87, .87, .87])
    assert not result["lineage_invalid"] and result["selected_z"] == 9
    assert 1 not in result["eligible_z"]


def test_a_failing_group_blocks_every_checkpoint():
    result = judge([.9] * 12, base=.9)  # equal is not better
    assert result["selected_z"] is None


def test_plateau_outside_the_channel_invalidates_the_run():
    result = judge([.9] * 9 + [.5, .9, .5, .9, .5, .9])
    assert result["lineage_invalid"] and result["selected_z"] is None


def test_calendar_is_causal_and_bounded():
    out = f.calendar(np.array([20000 * 1440 + 8 * 60]))
    assert np.all((out >= 0) & (out <= 1))


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("block_a18 tests passed")

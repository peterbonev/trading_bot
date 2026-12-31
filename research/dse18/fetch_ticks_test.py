"""Tests for fetch_ticks.py; no network."""
import calendar
import gzip
import lzma
import os
import tempfile

import fetch_ticks as f


def main():
    hour = calendar.timegm((2024, 1, 5, 13, 0, 0))
    assert f.url("EURUSD", hour) == f.FEED + "/EURUSD/2024/00/05/13h_ticks.bi5"
    raw = lzma.compress(f.RECORD.pack(1800500, 109502, 109500, 1.5, 2.0), format=lzma.FORMAT_ALONE)
    assert f.decode(raw, hour, 1e5) == [((hour + 1800) * 1000 + 500, 1.095, 1.09502, 3.5)]
    assert f.decode(b"", hour, 1e5) == []
    assert f.windows([1000, 2000, 90000]) == [[340, 5660], [89340, 93660]]
    assert [h - hour for h in f.hours([hour + 1800 - f.BEFORE, hour + 1800 + f.AFTER])] == [0, 3600]

    with tempfile.TemporaryDirectory() as folder:
        news = os.path.join(folder, "news.csv")
        with open(news, "w") as out:
            out.write("utc,Currency,Event,Actual,Forecast,Previous\n"
                      "2024-01-05 13:30:00,USD,NFP,216K,175K,173K\n"
                      "2024-01-05 15:00:00,USD,Speaks,,,\n")
        assert f.releases(news, {2024}) == [hour + 1800]
        cache = os.path.join(folder, "out", "cache")
        os.makedirs(cache)
        for h, content in ((hour, raw), (hour + 3600, b"")):  # pre-filled cache, so nothing is fetched
            name = f.re.sub(r"\W+", "_", f.url("EURUSD", h, "https://x"))[len("https_"):]
            with open(os.path.join(cache, name), "wb") as out:
                out.write(content)
        f.main(["--news", news, "--years", "2024", "--out", os.path.join(folder, "out"),
                "--base-url", "https://x"])
        with gzip.open(os.path.join(folder, "out", "EURUSD_ticks_2024_H1.csv.gz"), "rt") as result:
            assert result.read() == "DateTime,Bid,Ask,Volume\n20240105 13:30:00.500,1.09500,1.09502,3.50\n"
    print("fetch_ticks_test: ok")


if __name__ == "__main__":
    main()

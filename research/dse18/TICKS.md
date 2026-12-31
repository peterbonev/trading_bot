# Dukascopy bid/ask ticks around releases (research only)

`fetch_ticks.py` needs Python 3 and internet access to
`datafeed.dukascopy.com`; no account, key or extra package. It keeps 11 minutes
before to 61 minutes after each release.

    python fetch_ticks.py                      # EUR/USD 2022-2025 into ./ticks
    python ticks18.py --news data/news/high_impact_eur_usd_2020_2026.csv \
        --ticks ticks/EURUSD_ticks_*.csv.gz

On a phone: put `fetch_ticks.py` and the news CSV in one folder and run it with
Termux or Pydroid. Rerun to retry failed hours; files ending `_incomplete`
have gaps. `ticks18.py` also needs numpy and pandas.

The downloader has not run against the live feed from the development
workspace, which blocks that host. Its file format was checked on a real
Dukascopy hourly file; the address pattern (months numbered from 00) follows
public downloaders. Check that `range_bps_release_minute` is well above
`range_bps_10_minutes_before` in the `ticks18.py` output before using the
numbers. Keep downloaded data private; check Dukascopy's terms before sharing.

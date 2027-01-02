# Paper bot

Forecasts next-hour EUR/USDT volatility, warns about high-volatility hours and
records **simulated** trades. It holds no account or key and contains no code
that can send an order. It is not a production release under
[release-gates.md](release-gates.md): the release gate stays HOLD.

**No profitable strategy has been found.** The simulated rule is there to measure
results on live quotes, not to make money. A replay of 100 days of 2026 candles
gave 104 trades and -222 bps after an assumed 1 bps spread and 2 bps fee.

## What it does

- Data: Binance public EUR/USDT 1-minute candles and best bid/ask; ForexFactory
  weekly calendar (high-impact EUR and USD). No account needed.
- Model: `research/dse18/paper_volatility_v1.txt`, research weights fitted on Binance
  2025. The C forecasts match the research code (test `paper_bot_parity`).
- Hours: the FX week (Sunday 17:00 to Friday 17:00 New York).
- Simulated rule: with the 1-hour and 4-hour trend, enter when the 5-minute
  close breaks the 2-standard-deviation band against it. Only when volatility is
  in the middle or fourth fifth (target and stop 15 bps) or forecast high, 1.5
  times the 20-day average (30 bps). 240 minutes at most.
- Fills: buy at the ask, sell at the bid. Quotes are read about every 5 seconds,
  so a stop fills at the first quote seen beyond it. Minutes with no quote
  (outage, restart) are checked against their candles instead.
- Missing candles: up to 10 minutes are carried forward flat and logged, with no
  entry for an hour after. A longer gap stops forecasts until about 10 days of
  history rebuild, and you get an alert. Set `max_gap_fill_minutes=0` to never
  fill.
- The bot exits with an error if it cannot store a trade record.
- Blocks new entries: release window, wide spread, daily trade or loss limit,
  stale candles, calendar older than 24 hours, no quote, the last 10 minutes of
  the week, or a `KILL` file in the data folder (which also closes the position).

## Run it

Any always-on Linux machine: a Raspberry Pi, an old PC or a small cloud server.

    sudo deploy/paper/install.sh               # Debian, Ubuntu, Raspberry Pi OS
    docker compose -f deploy/paper/compose.yaml up -d --build   # or with Docker

Warm-up downloads 60 days of candles, then it logs a forecast every 5 minutes.

## Files in the data folder

- `journal.jsonl`: every simulated open and close; the bot rebuilds its state
  from it after a restart. If a line is damaged the bot refuses to start.
- `calendar_saved.csv`: releases seen so far.
- `KILL`: create to stop trading, delete to resume.

## Check on past data

    paper_bot --model research/dse18/paper_volatility_v1.txt --replay bars.csv \
        --news research/dse18/data/news/high_impact_eur_usd_2020_2026.csv

`bars.csv` rows: close time in epoch minutes, open, high, low, close.

## Known limits

- The live feeds have not been tried from the development workspace, which
  blocks them. The first run on your machine is the real test; the live loop was
  tested against recorded-shape responses only.
- EUR/USDT on Binance is a stand-in for EUR/USD, with thin trading.
- The model is not retrained automatically. Its news inputs were checked on 2023
  and 2024 data; January 2026 showed no gain.
- The calendar is a free third-party feed with no service guarantee.

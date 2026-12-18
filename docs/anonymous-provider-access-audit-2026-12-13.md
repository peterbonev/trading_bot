# Anonymous provider access audit — 2026-12-13

Scope: all 22 entries in training/anonymous_providers.json. Public web fetch service, without provider credentials. Direct urllib in the local build container failed DNS resolution. The web fetch service returns extracted text, not authenticated raw binary bytes or complete HTTP headers; no raw archive receipts were generated. Timeout/error classifications refer to that service and are not proof of global outage. A page listing is not a successful archive download. No provider is execution-qualified by this audit.

| Provider | Observed result | Qualification |
|---|---|---|
| dukascopy | EURUSD 2024-01-02 12h BI5 timeout; EURUSD 2024-01-03 and XAUUSD 2024-01-02 12h returned service-reported 503 | Raw archive HOLD |
| histdata | Public Generic ASCII tick pages list EURUSD and XAUUSD January 2024 ZIPs | POST download, decompression, provenance HOLD |
| fxcm | EURUSD 2018 week 2 tick gzip login_required; M1 candle gzip returned binary-like text; official README requires email request for tick data | Anonymous tick HOLD; bar sample candidate only |
| biquote | history?count=5 returned five bid/ask quotes each for EURUSD, GBPUSD, XAUUSD, XAGUSD. EURUSD/XAUUSD source ScoreCM.com; GBPUSD/XAGUSD source Broker 1. Dated EURUSD M1 request returned empty bars | Sampled quote access PASS; complete history and venue scope HOLD |
| algospecial | EURUSD M1 requests 2024-01-02..03, 2026-12-09..11 and 2026-12-10 returned zero rows; XAUUSD M15 sample timeout | Endpoint response PASS, data HOLD; paid full history not anonymous free |
| yahoo | Public EURUSD=X daily history HTML table returned | yfinance programmatic acquisition not exercised |
| forexsb | Public page says export moved into Strategy Builder Professional; five feeds named | File export not verified, not anonymous HTTP API |
| evtradelabs | Public catalog, prior-year M5+ listed; account needed for M1/current year | Download not exercised; Dukascopy lineage |
| candl | Public no-signup OHLC listing; mixed FXCM/HistData/Dukascopy with synthetic asks in some periods | Download not exercised; mixed lineage barred from execution |
| bluecapital | Public page offers up to 200k bars from Dukascopy ticks | Download not exercised; mirror |
| zorro | Public data archive links including EURUSDt1.zip; software email-gated | Archive bytes/lineage not verified |
| gain | Fetch service invalid_url for ratedata.gaincapital.com | HOLD, no origin status verified |
| forexite | Redirect to TradeRoom maintenance page | HOLD |
| stooq | EURUSD daily CSV request timed out | HOLD |
| frankfurter | Four EUR/USD daily observations Jan 2–5 2024 returned | Reference sample PASS |
| ecb | Four EUR/USD daily reference observations Jan 2–5 2024 returned | Reference sample PASS |
| boc | Four FXUSDCAD observations Jan 2–5 2024 returned | Reference sample PASS |
| fred | Four DEXUSEU observations Jan 2–5 2024 returned | Reference sample PASS; vintage HOLD |
| bis | Four D.US.USD.A rows Jan 2–5 2024, value 1 (identity series) | Endpoint sample PASS, nontrivial series pending |
| cftc | Two COT records from CSV $limit=2 | Macro sample PASS; date-filter/pagination and release lag pending |
| cboe | VIX CSV returned; final host cdn-api.cboe.com instead of cdn.cboe.com | Sample PASS via fetch service; existing same-host redirect guard may reject, use verified direct final URL after code review |
| fawaz | 2024-01-02 dated CDN and pages.dev paths 404; 2026-12-11 dated CDN and latest returned JSON with corresponding dates | Recent dated reference PASS; archive depth HOLD |

Primary evidence links:
- https://github.com/fxcm/MarketData (official access policy, historical FX candle sample range)
- https://www.histdata.com/f-a-q/ and https://www.histdata.com/f-a-q/data-files-detailed-specification/ (Generic ASCII bid/ask)
- https://biquote.io/api/EURUSD/history?count=5
- https://api.biquote.io/docs/ (bounded rolling history)
- https://www.algospecial.com/data-api/ (preview policy)
- https://cdn-api.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv

Next: run bounded actual raw downloads on a network-enabled host; verify response type, digest, decompression, tick chronology, bid/ask, coverage, license and venue identity. Do not equate public access to market-maker-specific execution qualification. Do not bypass login, throttling or paid endpoints. Keep unknown/mixed lineages separate. No runtime or registry logic changed by this audit.

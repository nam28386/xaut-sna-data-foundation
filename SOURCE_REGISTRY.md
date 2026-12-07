# Source registry v1 - planned, not live verified

All source availability starts UNVERIFIED. `configs/sources.json` contains bounded read-only REST probes and planned streams, not a promise of coverage. Verify current official docs, product-specific topics, authentication, rate limits and permissions before calling. Use official host only; no bypass of HTTP 403/451, IP or policy restrictions. Public API access does not grant redistribution rights.

| Source | Official reference | Scope |
|---|---|---|
| Binance Spot | https://developers.binance.com/docs/binance-spot-api-docs | XAUTUSDT discovery, depth, trades, bars, public WS |
| Binance USD-M | https://developers.binance.com/docs/derivatives/usds-margined-futures/general-info | XAUTUSDT discovery, depth, trades, OI, mark/index, funding, liquidation stream; verify current public/market WS route |
| Binance archive | https://github.com/binance/binance-public-data ; https://data.binance.vision/ | Daily/monthly M1/trades, checksum where available; no assumed L2 |
| Bybit | https://bybit-exchange.github.io/docs/v5/market/instrument ; https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook ; https://bybit-exchange.github.io/docs/v5/websocket/public/trade ; https://bybit-exchange.github.io/docs/v5/market/option-base-coins | Spot and linear, XAUT options baseCoin discovery, selected option books; verify active symbols and actual liquidity |
| Bybit archives | https://public.bybit.com/ ; https://www.bybit.com/en/market-data | Probe exact XAUT coverage and documented orderbook schema before downloads |
| Derive | https://github.com/derivexyz/derive-py | Official public SDK only; verify MAINNET configuration from current docs, get_all_currencies/get_all_instruments/get_ticker and public channels; no wallet, no account connection, no testnet-as-mainnet |
| Tardis | https://docs.tardis.dev/downloadable-csv-files ; https://api.tardis.dev/v1/exchanges | Discover XAUT coverage by venue, date and data type; only eligible free samples, verify terms |

F01/F11 optional external context: timestamped official macro release calendar, separately licensed GC/spot/USD/rates reference when available. FRED daily data is not an intraday lead-lag feed. Do not silently substitute XAUUSDT, XAUT on another venue, or stale index for missing data. No paid credentials in scope.

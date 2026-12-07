# Goal / scope v1

Project ID: xaut-sna-data-foundation. Status: DESIGN_ONLY / LIVE_NOT_RUN / NOT_REVIEWED.

Build first a reproducible data foundation for all 18 SNA families, not family classifiers. Historical bootstrap (30 days target only after one real day verifies), bounded live capture, valid L2 replay, options chain and trades, synchronized cross-venue inputs. Target no paid API spend; cloud compute/storage may have costs. All live or historical availability is initially UNVERIFIED.

P0: Binance XAUT spot and USD-M perp (instrument metadata, historical M1/trades, live trade/BBO/L2, mark/index/OI/funding); Bybit XAUT spot and linear perpetual (same, liquidation where available). P1: Bybit XAUT options chain (metadata, quotes, OI, IV, Greeks), public options trade tape and selected L2; Derive public derivatives as independent optional confirmation; historical L2 discovery (Bybit archives/Tardis free first-day samples). P2: discovery of dated futures only, optional external event/reference data for F01/F11 with separate identity and time contract. No hardcoded claims of listings or liquidity.

Must support meaningful observations for F01-F18, with explicit partial/blocked mechanism labels. F07 inventory and F08/F09 hedge mechanisms are unidentifiable from public anonymous data alone. Cross-venue ordering is not causality. User's next phase is measurements, only after approval.

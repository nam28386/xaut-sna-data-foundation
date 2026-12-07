# Data contract v1 (frozen starting point)

## Instrument identity
Canonical key = venue + market_type + native_symbol + effective listing/metadata version; include base/quote/settle currency, contract multiplier/unit, tick/lot step, expiry, strike, option type and underlying reference/index where relevant. Unknown unit or multiplier prevents cross-venue quantity aggregation. XAUTUSDT != XAUUSDT. Never synthesize dated futures when no live contract exists. Discover active instruments with pagination, retain dated/expired metadata and discovery timestamp; do not use today's list to reconstruct historical universe silently.

## Raw and normalized schema
Raw envelope: schema_version, source_id, connection_id, channel, instrument_key (nullable only before resolution), ingest_seq, local_receive_ts_ns, receive_clock_source, payload bytes or lossless encoding, payload_sha256, source timestamp fields unchanged, provenance/run_id. Write raw before transforming; use append-only rotated chunks, atomic close + hash/manifest. Separate raw snapshots from deltas; preserve entire message order per connection; no implied global ordering across feeds.

Normalized tables:
- instruments: key, effective_from, observed_at, symbol, product, currencies, tick/lot/multiplier, expiry/strike/type, status, native metadata ref.
- trades: event_ts_ns, exchange_publish_ts_ns nullable, receive_ts_ns nullable, available_ts_ns nullable, instrument_key, native trade ID/scope, price/quantity Decimal or integer ticks, native unit, taker_side BUY/SELL/UNKNOWN, aggregation flag, raw_ref, quality. Binance buyer_is_maker true -> SELL taker; do not merge aggregate and individual trades into a single total.
- book_updates: event/publish/receive/availability clocks, connection_id, native sequence/update range, snapshot_or_delta, price/side/absolute size (or native delta semantics explicitly versioned), raw_ref, quality. Size zero deletes level only where venue documents it.
- book_checkpoints: valid state hash, source sequence, top-N, depth scope, valid interval, raw refs; do not assume unobserved deeper levels.
- bars: interval, open/end times UTC, finality, OHLCV, native volume unit, trade source, raw refs; completed bar only at close, M5/M15/H1 derived from valid closed M1 or trades, not future data.
- futures_state: OI, unit, mark/index, funding, funding period/next funding, sample/availability clocks; no fabricated OI between updates. Preserve mark vs last vs index separately.
- liquidations: provider-reported side and semantics, native fields and aggregation/sampling limits, clocks; absence of reported events != no liquidation.
- option_chain: quote timestamp, strike/expiry/type, bid/ask and sizes, mark/last, bid/ask/mark IV, delta/gamma/vega/theta + model/units if known, OI and volume, underlying/index reference, stale/wide/one-sided quality, instrument metadata version. Null means missing; no zero substitution. Keep model Greeks distinct from executable prices.
- option_trades: native trade ID, instrument key, size/price/taker side if documented, execution/publish/receive clocks, IV/Greeks if provided at trade time; no hindsight Greeks joins.
- quality_intervals: source/instrument/channel, start/end, state, cause, detection and recovery timestamps, raw evidence ref.
- manifests: source/provider version, retrieval time, URL (no secret), date/coverage/units, schema version, sha256, parent hashes, code revision, count, errors, storage path, permission status, retention policy.

## Timing
UTC integer nanoseconds with explicit original unit; local display GMT+7 only. Separate event, publication, local receive and availability clocks. Historical archives lack actual historical local receipt; set UNKNOWN rather than invent; replay clock is a simulation, not verified live information-time. Never use future data for NOW; completed bars and observed options snapshots only. Keep clock offsets, cross-stream lag and uncertainty visible.

## Quality and recovery
Source states: UNVERIFIED, BLOCKED, UNAVAILABLE, PARTIAL, LIVE_VALID, STALE, INVALID, RECOVERING. Require documented snapshot/delta algorithm per venue, atomic event/batch handling, resync on invalidity, gap/overflow intervals, heartbeat, bounded queues, disk quotas and restart. Do not interpret a skipped global sequence in a filtered stream as loss without documented evidence. L2 is aggregated/public and cannot reconstruct individual order lifecycle. REST snapshot is not historical book.

Storage: raw compressed JSONL/ZIP outside Git; normalized partitioned Parquet by venue/product/date; DuckDB views; SQLite run manifest/health. Keep raw and synthetic separate. User-authorized persistent storage is required for real 24/7 collection; cloud workspace/CI artifact is temporary. Do not publish exchange data unless terms allow.

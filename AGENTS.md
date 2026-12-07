# XAUT SNA Data Foundation - agent contract

## Phạm vi theo giai đoạn

Nhánh Observatory được phép triển khai downstream offline theo [OBSERVATORY_SCOPE_V1](docs/OBSERVATORY_SCOPE_V1.md). Giữ riêng hợp đồng và cổng nghiệm thu Observatory. Các giới hạn lưu trữ, kiểm độc lập, quyền truy cập và cấm giao dịch vẫn áp dụng. Phạm vi Foundation gốc dưới đây tiếp tục chi phối mã và bằng chứng của Foundation.

## Mission
Build an auditable, public-data-only acquisition system for XAUT spot, perpetuals, discovered dated futures and options. The downstream consumer is the 18-family SNA Behavior Atlas, but do not implement behavior detectors, signals, backtests, ML, execution, frontend or an autonomous AI analyst in this repository phase.

Read `GOAL.md`, `DATA_CONTRACT.md`, `EVAL_CONTRACT.md`, `SOURCE_REGISTRY.md`, `configs/sources.json`, `configs/families.json`, `docs/BUILD_PLAN.md`, `HANDOFF.md`, `EVIDENCE.md` and `lessons.md` before changes. The family map is a frozen data-requirement contract, not a model. Preserve all 18 IDs and do not silently relax requirements. Propose versioned contract changes for review.

## Permissions and budget
- Public market-data-only requests, no account access, orders, wallets, credentials or paid APIs. No API key required for initial sources. Respect provider terms, geographic restrictions and rate limits; never evade restrictions.
- No automatic deployment, paid resources, schedules, destructive operations or main-branch merge. Work in a reviewable branch/PR. No secrets, real raw market data or oversized datasets in Git or logs. Do not upload licensed market data to CI artifacts without explicit permission.
- Cloud development tasks are bounded; do not pretend that Codex or GitHub Actions is a 24/7 service. Use explicit runtime limits, storage quotas, and stop conditions. Production collection is a separate approval/runtime.

## Engineering
Python 3.12, uv (generate real uv.lock), asyncio, HTTPX, websockets, Parquet/PyArrow, DuckDB and SQLite; add only necessary dependencies. Prefer modular monolith. Raw capture before transformation, immutable chunks, checksums, idempotent backfill, separate instrument keys/units. Preserve exchange, receive and availability clocks; never impute missing availability. Separate real and synthetic fixtures. Use Decimal or integer ticks for prices and quantities. Do not infer MBO/order lifetimes from L2; do not infer dealer position from OI. Separate XAUTUSDT from XAUUSDT and other assets.

## Evidence & execution
Document primary API contracts, retrieval date, actual requests (without secrets), status/error, payload schema and counts, local environment, instrument identity, timestamps, observed coverage and code revision. HTTP 200, WS ACK, a synthetic fixture and a REST snapshot do not prove a live L2 stream or a historical dataset. Empty/stale data is not zero. No silent success, no synthetic production data. Preserve raw licensed data only in authorized storage outside Git. Report all results in Vietnamese, keep code and identifiers in English.

## Exit
Run offline tests and the bounded public-data probes in a permitted environment. Record tests actually executed and blockers. Do not self-approve scientific claims. Return changed files, commands, observed capabilities, gaps, provenance, and 18-family input coverage. Update HANDOFF/EVIDENCE/lessons. Stop at DATA FOUNDATION; review before next stage.

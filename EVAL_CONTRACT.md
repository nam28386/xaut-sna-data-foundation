# Acceptance contract v1

No self-approval. Engineering tests do not validate the 18 market mechanisms. Gate statuses PASS/FAIL/PARTIAL/BLOCKED/NOT_RUN; evidence refs required.

| Gate | Required evidence |
|---|---|
| G0 contracts | 18 unique families, valid capability references, no silent edits; offline tests pass |
| G1 source discovery | Actual public REST response, instrument identity, semantic fields, error evidence, docs/version, network environment; paginated discovery; WS ACK AND real valid payload per supported channel |
| G2 historical | One verified daily archive first, source/hash/record count/timestamps/units; then bounded 30-day target if allowed; L2 coverage separately verified, no invented files |
| G3 capture | Finite 60-120 second real smoke, then 15-minute soak per feasible source; observe payload counts/stale intervals, snapshot sync, clean stop, no data in Git; no arbitrary retries of policy blocks |
| G4 reconstruction | Offline golden fixtures for snapshot/delta, deletion, duplicate/restart, gap/resync, unit/side/time, no negative quantities or crossed valid book (quarantine and diagnose); checksum same replay; reconcile trades and bars where comparable |
| G5 storage | Immutable chunk manifest, atomic writes/restart, actual Parquet query, retention and disk budget, no secret scan, real/synthetic separation |
| G6 coverage | Per-family required capabilities verified/partial/blocked, per-source/venue/time window; distinguish observed input vs mechanism evidence. F07/08/09 never claim actor identification; F01/11 need external context for causal mechanism |
| G7 independent review | Frozen candidate commit, independent reviewer reports bugs/limits and test rerun; no agent self-approval or relaxing tests |
| G8 operations | Only in authorized persistent runtime: 24h capture with uptime/gaps/storage/valid book coverage; if not run report NOT_RUN, never equate short cloud smoke with this gate |

No readiness claim until relevant gates actually pass. A partial foundation can be useful; explicitly state remaining missing streams. No empirical/backtest acceptance criteria at this phase.

## Offline fixture test matrix
Wrong asset XAUUSDT, missing multiplier, timestamps ms/us/ns, taker sign, archive duplicates, snapshot initialize not counted as additions, zero size delete, out-of-order deltas, explicit gap recovery, duplicate message identity (only if documented), options missing/stale quotes, replay deterministic hashes, bounded stop, storage and no-secret checks. Fixtures synthetic and marked.

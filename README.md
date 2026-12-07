# XAUT SNA Data Foundation

Starter for Codex Cloud + private GitHub. Public XAUT spot/perpetual/options data first, for all 18 SNA input contracts. No detectors, signals, research backtest or live trading. No production collector implemented yet.

## Start
Read `docs/CLOUD_SETUP.md`, `AGENTS.md`, `GOAL.md`, `DATA_CONTRACT.md`, `EVAL_CONTRACT.md`, `SOURCE_REGISTRY.md` and `docs/BUILD_PLAN.md`. Upload this folder's contents (including hidden files) to a new private repository and connect it to Codex Cloud. `prompts/MASTER_BUILD_PROMPT.md` is the initial task prompt.

Offline baseline, Python 3.12 (stdlib only):
```
python scripts/check_contracts.py
python -m unittest discover -s tests -v
```
Optional bounded REST probe, only when network access and terms permit:
```
python scripts/probe_rest.py --out evidence-local/rest-probe.json
```
This probe reports response shape and counts, not durable feed coverage. No market-data raw payload is written by the starter probe. It follows no redirects, performs at most one request per configured endpoint, uses no secrets and stops requests to a host after explicit access/rate-limit blocks. Review the output. Live WS and archive implementation are Codex tasks, not falsely marked complete.

Short Codex prompt: `Read AGENTS.md and prompts/MASTER_BUILD_PROMPT.md. Execute the bounded Data Foundation build plan, starting with real connectivity evidence; no behavior detectors. Report in Vietnamese and stop at the acceptance gates.`

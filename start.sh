#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
case "${1:-fixture}" in
  fixture) manifest="$(uv run --locked python -m observatory demo --fixture)" ;;
  manifest)
    if [[ $# -lt 2 ]]; then echo "Dùng start.sh manifest /đường/dẫn/manifest.json [cổng]." >&2; exit 2; fi
    manifest="$2" ;;
  *) echo "Dùng start.sh fixture hoặc start.sh manifest /đường/dẫn/manifest.json [cổng]." >&2; exit 2 ;;
esac
port="${3:-8765}"
echo "Manifest: $manifest"
echo "Mở http://127.0.0.1:$port/ · Ctrl+C để dừng."
exec uv run --locked python -m observatory serve "$manifest" --port "$port"

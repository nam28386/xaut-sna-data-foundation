#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
cd "$repo"
case "$(uname -s)" in Linux) ;; *) echo "Cần Linux hoặc WSL2." >&2; exit 2 ;; esac
if [[ "$repo" =~ ^/mnt/[a-zA-Z]/ ]]; then
  echo "Đặt checkout trong filesystem Linux của WSL2." >&2
  exit 2
fi
command -v uv >/dev/null || { echo "Cài uv trước khi chạy setup." >&2; exit 2; }
uv sync --locked --python 3.12
uv run --locked python scripts/check_contracts.py

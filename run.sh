#!/usr/bin/env bash
# Tạo video người dẫn trên Linux hoặc macOS. Ví dụ: bash run.sh --test
set -euo pipefail
export PYTHONUTF8=1
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$ROOT/.venv"
if ! cmp -s "$ROOT/requirements.txt" "$VENV/ok"; then   # cài lại khi requirements.txt thay đổi
    echo "Đang cài thư viện, chỉ lần đầu..."
    [[ -x "$VENV/bin/python" ]] || python3 -m venv "$VENV"
    "$VENV/bin/python" -m pip install -q --disable-pip-version-check -r "$ROOT/requirements.txt"
    cp "$ROOT/requirements.txt" "$VENV/ok"
fi
exec "$VENV/bin/python" "$ROOT/src/main.py" "$@"

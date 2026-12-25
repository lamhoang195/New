#!/usr/bin/env bash
# Tạo video người dẫn bằng model chạy trên GPU của server này, không cần API.
#
#   bash run-local.sh --test             video thử vài giây, nên chạy trước
#   bash run-local.sh                    dùng input/noi-dung.txt và ảnh trong input/
#   bash run-local.sh bai.txt anh.jpg    chỉ định file khác
#
# Tự mở tmux, tự bật conda "new", tự cài thư viện, tự tải model, tự chọn GPU trống.
# Mất kết nối SSH thì việc vẫn chạy; gõ lại "bash run-local.sh" để xem tiếp.
# Rời tmux mà không dừng việc: Ctrl+B rồi D. Dừng hẳn: Ctrl+C.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONDA_ENV="${CONDA_ENV:-new}"
LOCK="$ROOT/src/local/requirements.lock.txt"
die() { echo "LỖI: $*" >&2; exit 1; }

# --- tmux --------------------------------------------------------------------
# Dùng máy chủ tmux riêng (-L) để không lẫn với phiên của người khác cùng tài khoản.
if [[ -z "${TMUX:-}" && -z "${NO_TMUX:-}" && -t 0 && -t 1 ]]; then
    if command -v tmux >/dev/null; then
        TMUX_NAME="video-$(printf '%s' "$ROOT" | cksum | cut -d' ' -f1)"
        if tmux -L "$TMUX_NAME" has-session -t video 2>/dev/null; then
            if [[ "$(tmux -L "$TMUX_NAME" show-options -gqv @done)" == 1 ]]; then
                tmux -L "$TMUX_NAME" kill-server   # lần trước đã xong, chỉ còn màn hình kết quả
                sleep 1
            else
                echo "Đang có một việc chạy dở, mở lại màn hình của việc đó (không tạo việc mới)..."
                sleep 2
                exec tmux -u -L "$TMUX_NAME" attach-session -t video
            fi
        fi
        export VIDEO_TMUX="$TMUX_NAME"
        exec tmux -u -L "$TMUX_NAME" new-session -s video -c "$PWD" bash "$ROOT/run-local.sh" "$@"
    fi
    echo "CẢNH BÁO: máy không có tmux, mất kết nối SSH thì việc sẽ dừng."
fi
if [[ -n "${VIDEO_TMUX:-}" ]]; then
    hold() {   # giữ màn hình để đọc kết quả, vì tmux đóng ngay khi script kết thúc
        local code=$?
        trap - EXIT
        tmux -L "$VIDEO_TMUX" set-option -g @done 1 2>/dev/null || true
        if (( code )); then echo "Dừng với mã lỗi $code. Nhật ký: ${LOG:-chưa có}"; fi
        echo "Nhấn Enter để đóng."
        read -r || true
        exit "$code"
    }
    trap hold EXIT
fi

mkdir -p "$ROOT/logs"
LOG="$ROOT/logs/$(date +%Y%m%d_%H%M%S).log"
exec > >(tee -ia "$LOG") 2>&1   # -i: Ctrl+C không làm mất phần nhật ký cuối
command -v nvidia-smi >/dev/null || die "không tìm thấy nvidia-smi, script này cần server có GPU NVIDIA"

# --- Conda -------------------------------------------------------------------
find_conda() {
    local parent name conda_bin
    for parent in "$ROOT" "$ROOT/.." "$HOME" /opt; do
        for name in miniforge3 miniconda3 anaconda3 mambaforge conda; do
            if [[ -f "$parent/$name/etc/profile.d/conda.sh" && -x "$parent/$name/bin/conda" ]]; then
                (cd "$parent/$name" && pwd)
                return
            fi
        done
    done
    conda_bin="${CONDA_EXE:-$(type -P conda)}"
    [[ -x "$conda_bin" ]] && "$conda_bin" info --base
}
if ! CONDA_BASE="$(find_conda)"; then
    echo "Máy chưa có conda, đang cài Miniforge vào $ROOT/miniforge3..."
    CONDA_BASE="$ROOT/miniforge3"
    rm -rf "$CONDA_BASE"   # chỉ có thể là bản cài dở của lần trước
    curl -fL --retry 3 -o "$ROOT/logs/miniforge.sh" \
        https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-x86_64.sh \
        || die "không tải được Miniforge"
    bash "$ROOT/logs/miniforge.sh" -b -p "$CONDA_BASE" || die "không cài được Miniforge"
    rm "$ROOT/logs/miniforge.sh"
fi
set +u   # script của conda dùng biến chưa khai báo
# shellcheck disable=SC1091
source "$CONDA_BASE/etc/profile.d/conda.sh"
if ! conda env list | awk '{print $1}' | grep -xF "$CONDA_ENV" >/dev/null; then
    echo "Tạo môi trường conda '$CONDA_ENV' với Python 3.10..."
    conda create -y -n "$CONDA_ENV" --override-channels -c conda-forge python=3.10 pip \
        || die "không tạo được môi trường '$CONDA_ENV'"
fi
conda activate "$CONDA_ENV" || die "không bật được môi trường '$CONDA_ENV'"
set -u
echo "Conda: $CONDA_PREFIX"

export PYTHONNOUSERSITE=1       # không lẫn thư viện trong ~/.local
export PYTHONUNBUFFERED=1 PYTHONUTF8=1 PYTHONWARNINGS=ignore
export HF_HOME="$ROOT/models/hf-cache"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export TORCHDYNAMO_DISABLE=1    # không cần trình biên dịch C++

[[ "$(command -v python)" == "$CONDA_PREFIX"/* ]] || die "python không thuộc môi trường '$CONDA_ENV'"
[[ "$(python -c 'import sys; print("%d.%d" % sys.version_info[:2])')" == "3.10" ]] \
    || die "môi trường '$CONDA_ENV' đã có nhưng không phải Python 3.10. Dùng tên khác: CONDA_ENV=video bash run-local.sh"

# --- Cài thư viện, chỉ lần đầu -----------------------------------------------
if ! command -v ffprobe >/dev/null || ! ffmpeg -hide_banner -encoders 2>/dev/null | grep -c libx264 >/dev/null; then
    echo "Cài ffmpeg..."
    conda install -y -n "$CONDA_ENV" --override-channels -c conda-forge "ffmpeg>=6" || die "không cài được ffmpeg"
    hash -r
fi
MARK="$CONDA_PREFIX/.video-module-$(sha256sum "$LOCK" | cut -c1-16)"
if [[ ! -f "$MARK" ]]; then
    echo "Cài thư viện Python..."
    python -m pip install --no-deps -r "$LOCK" \
        --extra-index-url https://download.pytorch.org/whl/cu121 || die "cài thư viện không thành công"
    touch "$MARK"
fi

# --- Tạo video: main.py tự tải model khi cần -----------------------------------
python "$ROOT/src/main.py" --local "$@"

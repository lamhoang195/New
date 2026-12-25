#!/usr/bin/env bash
# Tạo video người dẫn từ nội dung và ảnh chân dung.
#
#   bash run.sh                          dùng input/noi-dung.txt và ảnh trong input/
#   bash run.sh --test                   chỉ làm câu đầu tiên để xem thử
#   bash run.sh bai.txt anh.jpg          chỉ định file khác
#
# Script tự mở tmux và tự bật conda. Mất kết nối SSH thì việc vẫn chạy tiếp; đăng nhập lại
# rồi gõ "bash run.sh" để xem tiếp. Muốn rời tmux mà không dừng việc: Ctrl+B rồi D.
# Lần đầu script tự cài thư viện và tải model; các lần sau bỏ qua bước này.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
die() { echo "LỖI: $*" >&2; exit 1; }

# --- tmux --------------------------------------------------------------------
# Dùng máy chủ tmux riêng (-L) để không lẫn với phiên của người khác cùng tài khoản,
# và để các biến như MAX_GPUS=2 truyền được vào trong.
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
        exec tmux -u -L "$TMUX_NAME" new-session -s video -c "$PWD" bash "$ROOT/run.sh" "$@"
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

set -a
# shellcheck source=config.env
source "$ROOT/config.env"
INFINITETALK_DIR="$ROOT/third_party/InfiniteTalk"
LORA_FILE="lightx2v/loras/Wan21_I2V_14B_lightx2v_cfg_step_distill_lora_rank64.safetensors"
HF_HOME="$MODELS_DIR/hf-cache"
PYTHONNOUSERSITE=1       # không lẫn thư viện trong ~/.local
PYTHONUNBUFFERED=1
PYTHONIOENCODING=utf-8
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
TORCHDYNAMO_DISABLE=1    # không cần trình biên dịch C++
PYTHONWARNINGS=ignore
set +a

mkdir -p "$ROOT/logs"
LOG="$ROOT/logs/$(date +%Y%m%d_%H%M%S).log"
exec > >(tee -ia "$LOG") 2>&1   # -i: Ctrl+C không làm mất phần nhật ký cuối

# --- Conda -------------------------------------------------------------------
find_conda() {   # ưu tiên conda đặt cạnh hoặc trong thư mục dự án
    local parent name
    for parent in "$ROOT/.." "$ROOT" "$HOME" /opt; do
        for name in miniforge3 miniconda3 anaconda3 mambaforge conda; do
            if [[ -f "$parent/$name/etc/profile.d/conda.sh" && -x "$parent/$name/bin/conda" ]]; then
                (cd "$parent/$name" && pwd)
                return
            fi
        done
    done
    local conda_bin="${CONDA_EXE:-$(type -P conda)}"
    [[ -x "$conda_bin" ]] && "$conda_bin" info --base
}
if ! CONDA_BASE="$(find_conda)"; then
    HERE="$(dirname "$ROOT")"
    [[ -d "$HERE/miniforge3" ]] && echo "Thư mục $HERE/miniforge3 có nhưng conda chưa cài xong." \
        "Nếu bộ cài không còn chạy, hãy xóa thư mục đó rồi cài lại."
    die "không tìm thấy conda. Cài bằng: bash $HERE/miniforge.sh -b -p $HERE/miniforge3"
fi
set +u   # script của conda dùng biến chưa khai báo
# shellcheck disable=SC1091
source "$CONDA_BASE/etc/profile.d/conda.sh"
if ! conda activate "$CONDA_ENV" 2>/dev/null; then
    echo "Chưa có môi trường '$CONDA_ENV', đang tạo với Python 3.10..."
    conda create -y -n "$CONDA_ENV" python=3.10 || die "không tạo được môi trường '$CONDA_ENV'"
    conda activate "$CONDA_ENV" || die "không bật được môi trường '$CONDA_ENV'"
fi
set -u
echo "Conda: $CONDA_PREFIX"

[[ "$(python -c 'import sys; print("%d.%d" % sys.version_info[:2])')" == "3.10" ]] \
    || die "môi trường '$CONDA_ENV' phải là Python 3.10. Tạo lại bằng: conda create -y -n $CONDA_ENV python=3.10"
[[ "$(command -v python)" == "$CONDA_PREFIX"/* ]] || die "python không thuộc môi trường '$CONDA_ENV'"
command -v nvidia-smi >/dev/null || die "không tìm thấy nvidia-smi"

# --- Cài đặt lần đầu ---------------------------------------------------------
if ! command -v ffprobe >/dev/null || ! ffmpeg -hide_banner -encoders 2>/dev/null | grep -c libx264 >/dev/null; then
    echo "Cài ffmpeg..."
    conda install -y -n "$CONDA_ENV" -c conda-forge --freeze-installed "ffmpeg>=6" || die "không cài được ffmpeg"
    hash -r
fi

MARK="$CONDA_PREFIX/.video-module-$(sha256sum "$ROOT/requirements.lock.txt" | cut -c1-16)"
if [[ ! -f "$MARK" ]]; then
    echo "Cài thư viện Python (chỉ lần đầu)..."
    python -m pip install --no-deps -r "$ROOT/requirements.lock.txt" \
        --extra-index-url https://download.pytorch.org/whl/cu121 || die "cài thư viện không thành công"
    touch "$MARK"
fi

python "$ROOT/src/setup_models.py"

# --- Tạo video ---------------------------------------------------------------
python "$ROOT/src/main.py" "$@"

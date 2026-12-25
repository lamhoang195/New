#!/usr/bin/env bash
# Tạo video người dẫn từ nội dung và ảnh chân dung.
#
#   bash run.sh                          dùng input/noi-dung.txt và ảnh trong input/
#   bash run.sh --test                   chỉ làm câu đầu tiên để xem thử
#   bash run.sh bai.txt anh.jpg          chỉ định file khác
#
# Lần đầu script tự cài thư viện và tải model; các lần sau bỏ qua bước này.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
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

die() { echo "LỖI: $*" >&2; exit 1; }

mkdir -p "$ROOT/logs"
LOG="$ROOT/logs/$(date +%Y%m%d_%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1

# --- Conda -------------------------------------------------------------------
find_conda() {
    if [[ -n "${CONDA_EXE:-}" && -x "${CONDA_EXE:-}" ]]; then echo "$CONDA_EXE"; return; fi
    if type -P conda; then return; fi
    local base
    for base in "$HOME"/{miniconda3,anaconda3,miniforge3,mambaforge} /opt/{conda,miniconda3,anaconda3,miniforge3}; do
        if [[ -x "$base/bin/conda" ]]; then echo "$base/bin/conda"; return; fi
    done
    return 1
}
CONDA_BIN="$(find_conda)" || die "không tìm thấy conda"
CONDA_BASE="$("$CONDA_BIN" info --base)"
set +u   # script của conda dùng biến chưa khai báo
# shellcheck disable=SC1091
source "$CONDA_BASE/etc/profile.d/conda.sh"
conda activate "$CONDA_ENV" \
    || die "chưa có môi trường '$CONDA_ENV'. Tạo bằng: conda create -y -n $CONDA_ENV python=3.10"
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

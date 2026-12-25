"""Tạo giọng đọc tiếng Việt bằng VieNeu-TTS, chỉ dùng CPU.

Chạy như tiến trình riêng: python tts.py viec.json
"""
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf


def trim_silence(wav, threshold=0.004, keep=960):
    loud = np.flatnonzero(np.abs(wav) > threshold)
    if not loud.size:
        return wav
    return wav[max(loud[0] - keep, 0):loud[-1] + keep]


def main():
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    from vieneu import Vieneu

    # device="cpu" là bắt buộc: để "auto" thì VieNeu sẽ tự chiếm GPU khi thấy PyTorch.
    tts = Vieneu(device="cpu")
    if job["voice_sample"]:
        voice = {"ref_audio": job["voice_sample"]}
    else:
        name = job["voice"] or None
        if name and tts.resolve_voice_name(name) is None:
            names = ", ".join(v for _, v in tts.list_preset_voices())
            sys.exit(f"LỖI: không có giọng '{name}'. Các giọng có sẵn: {names}")
        voice = {"voice": name}

    for i, item in enumerate(job["items"], 1):
        out = Path(item["wav"])
        if out.exists():
            continue
        wav = np.asarray(tts.infer(item["text"], **voice), dtype=np.float32).reshape(-1)
        if wav.size < tts.sample_rate // 10 or not np.isfinite(wav).all():
            sys.exit(f"LỖI: không tạo được giọng cho câu: {item['text']}")
        tmp = out.with_suffix(".tmp.wav")
        sf.write(tmp, trim_silence(wav), tts.sample_rate)
        tmp.replace(out)
        print(f"  giọng đọc {i}/{len(job['items'])}", flush=True)


if __name__ == "__main__":
    main()

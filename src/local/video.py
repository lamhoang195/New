"""Chia việc cho GPU: mỗi đoạn giọng đọc -> một video có tiếng, tạo bằng worker.py."""
import json
import os
import signal
import subprocess
import sys
import time
import wave
from pathlib import Path

from local import gpu, setup_models

HERE = Path(__file__).resolve().parent
FPS = 25
MIN_FRAMES = 90        # InfiniteTalk cần hơn 81 khung hình cho mỗi đoạn
LEAD_SECONDS = 0.2     # khoảng lặng đầu mỗi đoạn
MAX_GPUS = 2           # chặn trên, dù cấu hình ghi lớn hơn
LORA = "lightx2v/loras/Wan21_I2V_14B_lightx2v_cfg_step_distill_lora_rank64.safetensors"


class LocalError(Exception):
    pass


def read_options(settings, root):
    """Đọc và kiểm tra các dòng LOCAL_ trong config.env."""
    def get(name, default):
        return str(settings.get(f"LOCAL_{name}") or default)

    try:
        options = {
            "mode": get("MODE", "fast"), "size": get("SIZE", "720"), "seed": int(get("SEED", 42)),
            "gpus": max(1, min(int(get("GPUS", 1)), MAX_GPUS)),
            "allowed": tuple(int(x) for x in get("ALLOWED_GPUS", "").replace(",", " ").split()),
            "models": root / Path(get("MODELS_DIR", "models")).expanduser(),
            "source": root / "third_party/InfiniteTalk", "prompt": settings["PROMPT"]}
    except ValueError:
        raise LocalError("LOCAL_SEED, LOCAL_GPUS và LOCAL_ALLOWED_GPUS phải là số") from None
    if options["mode"] not in ("fast", "quality"):
        raise LocalError("LOCAL_MODE phải là fast hoặc quality")
    if options["size"] not in ("480", "720"):
        raise LocalError("LOCAL_SIZE phải là 480 hoặc 720")
    return options


def pad_audio(source, target):
    """Thêm khoảng lặng để độ dài là số nguyên khung hình. Trả về số khung hình."""
    with wave.open(str(source)) as audio:
        rate, data = audio.getframerate(), audio.readframes(audio.getnframes())
    data = bytes(2 * int(LEAD_SECONDS * rate)) + data   # mono, 16 bit
    size = 2 * rate // FPS
    frames = max(-(-len(data) // size), MIN_FRAMES)
    with wave.open(str(target), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(data.ljust(frames * size, b"\0"))
    return frames


def die_with_parent():
    """Linux: worker tự tắt nếu tiến trình chính chết, để không giữ GPU vô ích."""
    import ctypes
    ctypes.CDLL("libc.so.6").prctl(1, signal.SIGTERM)


def make_videos(items, photo, options, work):
    """items: [(file WAV, file video cần tạo)]. Video đã có thì bỏ qua."""
    segments, seen = [], set()   # hai đoạn giọng giống hệt nhau dùng chung một video
    for number, (audio, video) in enumerate(items, 1):
        if not video.exists() and video not in seen:
            seen.add(video)
            wav = video.with_suffix(".wav")
            segments.append({"number": number, "frames": pad_audio(audio, wav),
                             "wav": str(wav), "video": str(video)})
    if not segments:
        return
    setup_models.fetch_source(options["source"])
    setup_models.fetch_models(options["models"])
    want = min(options["gpus"], len(segments))   # ít đoạn hơn số GPU thì không xin thừa
    with gpu.acquire(want, options["allowed"]) as cards:
        print(f"  Dùng GPU {', '.join(str(index) for index, _ in cards)}", flush=True)
        queues = [[] for _ in cards]
        for segment in sorted(segments, key=lambda s: -s["frames"]):
            min(queues, key=lambda q: sum(s["frames"] for s in q)).append(segment)
        try:
            run_workers(cards, queues, photo, options, work)
        finally:
            for segment in segments:
                Path(segment["wav"]).unlink()
    missing = [s["number"] for s in segments if not Path(s["video"]).exists()]
    if missing:
        raise LocalError(f"chưa tạo được đoạn {missing}, xem thông báo phía trên. Các đoạn đã "
                         "xong được giữ lại, chạy lại đúng lệnh cũ để làm tiếp.")


def run_workers(cards, queues, photo, options, work):
    workers = []
    try:
        for (index, uuid), queue in zip(cards, queues):
            job = work / f"worker_{index}.json"
            job.write_text(json.dumps({
                "gpu_index": index, "photo": str(photo), "segments": queue, "lora": LORA,
                "models": str(options["models"]), "infinitetalk": str(options["source"]),
                **{key: options[key] for key in ("mode", "size", "seed", "prompt")},
            }, ensure_ascii=False), encoding="utf-8")
            # Worker chỉ nhìn thấy đúng GPU được cấp.
            workers.append(subprocess.Popen(
                [sys.executable, str(HERE / "worker.py"), str(job)],
                env={**os.environ, "CUDA_VISIBLE_DEVICES": uuid},
                preexec_fn=die_with_parent if sys.platform == "linux" else None))
        while any(w.poll() is None for w in workers) and not any(w.poll() for w in workers):
            time.sleep(1)   # một worker lỗi thì dừng cả nhóm để trả GPU
    finally:
        for w in workers:
            if w.poll() is None:
                w.terminate()
        for w in workers:
            try:
                w.wait(timeout=30)
            except subprocess.TimeoutExpired:
                w.kill()
                w.wait()
        for index, _ in cards:
            (work / f"worker_{index}.json").unlink(missing_ok=True)

"""Nội dung + ảnh chân dung -> video người dẫn. Được gọi từ run.sh."""
import argparse
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import soundfile as sf
from PIL import Image, ImageOps

import gpu
import script_text

ROOT = Path(__file__).resolve().parent.parent
FPS = 25
RATE = 48000
SAMPLES_PER_FRAME = RATE // FPS
MIN_FRAMES = 90        # InfiniteTalk cần hơn 81 khung hình cho mỗi đoạn
MAX_GPUS_LIMIT = 2     # chặn trên, dù cấu hình ghi lớn hơn
PHOTO_TYPES = (".jpg", ".jpeg", ".png", ".webp")


def fail(message):
    sys.exit(f"LỖI: {message}")


def read_settings():
    env = os.environ.get
    settings = {
        "mode": env("MODE", "fast"), "size": env("SIZE", "480"), "seed": int(env("SEED", "42")),
        "voice": env("VOICE", "").strip(), "voice_sample": env("VOICE_SAMPLE", "").strip(),
        "prompt": " ".join(env("PROMPT", "").split()),
        "max_segment": float(env("MAX_SEGMENT_SECONDS", "40")),
    }
    if settings["mode"] not in ("fast", "quality"):
        fail("MODE phải là fast hoặc quality")
    if settings["size"] not in ("480", "720"):
        fail("SIZE phải là 480 hoặc 720")
    if not settings["prompt"]:
        fail("PROMPT trong config.env đang trống")
    if not 5 <= settings["max_segment"] <= 60:
        fail("MAX_SEGMENT_SECONDS phải từ 5 đến 60")
    if settings["voice_sample"]:
        sample = (ROOT / settings["voice_sample"]).resolve()
        if not sample.is_file():
            fail(f"không thấy file giọng mẫu {sample}")
        settings["voice_sample"] = str(sample)
    return settings


def find_photo(given):
    if given:
        path = Path(given)
        if not path.is_file():
            fail(f"không thấy ảnh {path}")
        return path
    found = sorted(p for p in (ROOT / "input").iterdir() if p.suffix.lower() in PHOTO_TYPES)
    if len(found) != 1:
        fail(f"thư mục input phải có đúng 1 ảnh ({', '.join(PHOTO_TYPES)}), đang có {len(found)}")
    return found[0]


def prepare_photo(source, target):
    """Xoay đúng chiều, bỏ nền trong suốt, kiểm tra kích thước và cảnh báo ảnh khó dùng."""
    try:
        image = ImageOps.exif_transpose(Image.open(source))
        image.load()
    except OSError as error:
        fail(f"không đọc được ảnh {source}: {error}")
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        image = Image.alpha_composite(Image.new("RGBA", image.size, "white"), image)
    image = image.convert("RGB")
    if min(image.size) < 480:
        fail(f"ảnh quá nhỏ ({image.width}x{image.height}), cạnh ngắn cần ít nhất 480 điểm ảnh")
    image.thumbnail((2048, 2048), Image.LANCZOS)
    image.save(target)

    import cv2
    gray = np.array(image.convert("L"))
    detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    smallest = max(min(image.size) // 12, 30)
    faces = detector.detectMultiScale(gray, 1.1, 8, minSize=(smallest, smallest))
    if len(faces) == 0:
        print("CẢNH BÁO: không nhận ra khuôn mặt nhìn thẳng trong ảnh, khẩu hình có thể kém.")
    elif len(faces) > 1:
        print("CẢNH BÁO: ảnh có vẻ có nhiều hơn một khuôn mặt, nên dùng ảnh một người.")
    elif faces[0][3] > image.height * 0.42:
        print("CẢNH BÁO: khuôn mặt chiếm phần lớn ảnh nên có thể không thấy tay. "
              "Muốn có cử động tay, hãy dùng ảnh nửa người thấy rõ hai bàn tay.")


def make_speech(sentences, settings, work):
    items = [{"text": text, "wav": str(work / f"cau_{i:03d}.wav")}
             for i, (text, _) in enumerate(sentences)]
    job = work / "tts.json"
    job.write_text(json.dumps({"voice": settings["voice"], "voice_sample": settings["voice_sample"],
                               "items": items}, ensure_ascii=False), encoding="utf-8")
    if not all(Path(item["wav"]).exists() for item in items):
        # CUDA_VISIBLE_DEVICES rỗng: bước giọng đọc không được phép thấy GPU nào.
        result = subprocess.run([sys.executable, str(ROOT / "src/tts.py"), str(job)],
                                env={**os.environ, "CUDA_VISIBLE_DEVICES": ""})
        if result.returncode:
            fail("bước tạo giọng đọc không thành công, xem thông báo phía trên")
    clips = []
    for item, (_, gap) in zip(items, sentences):
        wav, rate = sf.read(item["wav"], dtype="float32")
        if rate != RATE:
            fail(f"giọng đọc có tần số {rate} Hz, cần {RATE} Hz")
        clips.append(np.concatenate([wav, np.zeros(int(gap * RATE), np.float32)]))
    return clips


def make_segments(clips, settings, work):
    """Gom câu thành đoạn; độ dài mỗi đoạn là số nguyên khung hình để tiếng khớp hình."""
    segments = []
    lead = np.zeros(int(0.2 * RATE), np.float32)
    durations = [len(c) / RATE for c in clips]
    for number, (start, end) in enumerate(
            script_text.group(durations, settings["max_segment"]), 1):
        wav = np.concatenate([lead, *clips[start:end]])
        frames = max(-(-len(wav) // SAMPLES_PER_FRAME), MIN_FRAMES)
        wav = np.pad(wav, (0, frames * SAMPLES_PER_FRAME - len(wav)))
        path = work / f"doan_{number:02d}.wav"
        sf.write(path, wav, RATE)
        segments.append({"number": number, "wav": str(path), "frames": frames,
                         "video": str(work / f"doan_{number:02d}.mp4")})
    return segments


def die_with_parent():
    """Linux: worker tự tắt nếu tiến trình chính chết, để không giữ GPU vô ích."""
    import ctypes
    ctypes.CDLL("libc.so.6").prctl(1, signal.SIGTERM)


def run_workers(segments, photo, settings, work):
    todo = [s for s in segments if not Path(s["video"]).exists()]
    if not todo:
        return
    allowed = tuple(int(x) for x in os.environ.get("ALLOWED_GPUS", "").replace(",", " ").split())
    limit = max(1, min(int(os.environ.get("MAX_GPUS", "1")), MAX_GPUS_LIMIT))
    want = min(limit, len(todo))  # ít đoạn hơn số GPU thì không xin thừa
    with gpu.acquire(want, allowed) as cards:
        print(f"Dùng {len(cards)} GPU: {', '.join(str(index) for index, _ in cards)}", flush=True)
        queues = [[] for _ in cards]
        for segment in sorted(todo, key=lambda s: -s["frames"]):
            min(queues, key=lambda q: sum(s["frames"] for s in q)).append(segment)
        workers = []
        try:
            for (index, uuid), queue in zip(cards, queues):
                job = work / f"worker_{index}.json"
                job.write_text(json.dumps({
                    "gpu_index": index, "photo": str(photo), "segments": queue,
                    "models": os.environ["MODELS_DIR"], "lora": os.environ["LORA_FILE"],
                    "infinitetalk": os.environ["INFINITETALK_DIR"],
                    **{k: settings[k] for k in ("mode", "size", "seed", "prompt")},
                }, ensure_ascii=False), encoding="utf-8")
                workers.append(subprocess.Popen(
                    [sys.executable, str(ROOT / "src/worker.py"), str(job)],
                    env={**os.environ, "CUDA_VISIBLE_DEVICES": uuid},
                    preexec_fn=die_with_parent if sys.platform == "linux" else None))
            while any(w.poll() is None for w in workers):
                if any(w.poll() for w in workers):
                    break  # một worker lỗi: dừng cả nhóm để trả GPU
                time.sleep(1)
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
    missing = [s["number"] for s in todo if not Path(s["video"]).exists()]
    if missing:
        fail(f"chưa tạo được đoạn {missing}. Các đoạn đã xong được giữ lại, "
             "chạy lại đúng lệnh cũ để làm tiếp.")


def video_size(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return tuple(int(x) for x in out.strip().split(",")[:2])


def compose(segments, target):
    """Nối các đoạn, gắn nhãn AI, cân bằng âm lượng."""
    width, height = video_size(segments[0]["video"])
    zoom = max(1.0, float(os.environ.get("PUNCH_IN", "1.08")))
    inputs, chains, streams = [], [], ""
    for i, segment in enumerate(segments):
        inputs += ["-i", segment["video"], "-i", segment["wav"]]
        # Đoạn chẵn phóng nhẹ, giống đổi cỡ máy quay, để che chỗ nối giữa hai đoạn.
        factor = zoom if i % 2 else 1.0
        w, h = round(width * factor / 2) * 2, round(height * factor / 2) * 2
        chains.append(f"[{2 * i}:v]scale={w}:{h}:flags=lanczos,"
                      f"crop={width}:{height}:(iw-ow)/2:(ih-oh)/4,setsar=1[v{i}]")
        streams += f"[v{i}][{2 * i + 1}:a]"
    label = len(inputs) // 2
    margin = round(min(width, height) * 0.03)
    chains += [
        f"{streams}concat=n={len(segments)}:v=1:a=1[video][audio]",
        f"[{label}:v]scale={round(min(width, height) * 0.4 / 2) * 2}:-2[label]",
        f"[video][label]overlay={margin}:{margin},fps={FPS},format=yuv420p[vout]",
        f"[audio]loudnorm=I=-16:TP=-1.5:LRA=11,aresample={RATE}[aout]"]
    tmp = target.with_suffix(".tmp.mp4")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-i", str(ROOT / "assets/nhan-ai.png"),
         "-filter_complex", ";".join(chains), "-map", "[vout]", "-map", "[aout]",
         "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-c:a", "aac", "-b:a", "192k",
         "-metadata", "comment=AI-generated content / Noi dung tao boi AI",
         "-movflags", "+faststart", str(tmp)], check=True)
    tmp.replace(target)


def main():
    parser = argparse.ArgumentParser(prog="run.sh")
    parser.add_argument("content", nargs="?", default=str(ROOT / "input/noi-dung.txt"))
    parser.add_argument("photo", nargs="?")
    parser.add_argument("--test", action="store_true", help="chỉ làm vài giây đầu để xem thử")
    args = parser.parse_args()
    # Bị đóng cửa sổ hay kill cũng phải dọn worker và trả GPU.
    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: sys.exit("Đã dừng."))

    started = time.time()
    settings = read_settings()
    content = Path(args.content)
    if not content.is_file():
        fail(f"không thấy file nội dung {content}")
    try:
        sentences = script_text.split_sentences(content.read_text(encoding="utf-8-sig"))
    except UnicodeDecodeError:
        fail(f"{content} không phải UTF-8, hãy lưu lại với bảng mã UTF-8")
    if not sentences:
        fail(f"{content} đang trống")
    if args.test:
        sentences = sentences[:1]
    source = find_photo(args.photo)

    digest = hashlib.sha256(json.dumps([sentences, settings], ensure_ascii=False).encode())
    digest.update(source.read_bytes())
    if settings["voice_sample"]:
        digest.update(Path(settings["voice_sample"]).read_bytes())
    work = ROOT / "work" / digest.hexdigest()[:12]
    work.mkdir(parents=True, exist_ok=True)

    print("1/4 Kiểm tra ảnh", flush=True)
    photo = work / "anh.png"
    prepare_photo(source, photo)
    print("2/4 Tạo giọng đọc (CPU, không dùng GPU)", flush=True)
    segments = make_segments(make_speech(sentences, settings, work), settings, work)
    seconds = sum(s["frames"] for s in segments) / FPS
    print(f"3/4 Tạo video: {seconds:.0f} giây, chia {len(segments)} đoạn, "
          f"chế độ {settings['mode']}, {settings['size']}p", flush=True)
    run_workers(segments, photo, settings, work)
    print("4/4 Nối đoạn và gắn nhãn AI", flush=True)
    output = ROOT / "output"
    output.mkdir(exist_ok=True)
    target = output / f"video_{datetime.now():%Y%m%d_%H%M%S}{'_thu' if args.test else ''}.mp4"
    compose(segments, target)
    shutil.rmtree(work)
    print(f"XONG sau {(time.time() - started) / 60:.1f} phút: {target}")


if __name__ == "__main__":
    main()

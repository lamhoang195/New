"""Whisper nghe lại giọng đọc, ghi mốc từng từ. Chạy bằng Python có faster-whisper: nghe.py <wav> <ra.json> <model>"""
import json, sys
import soundfile as sf, soxr
from faster_whisper import WhisperModel
a, sr = sf.read(sys.argv[1], dtype="float32")
m = WhisperModel(sys.argv[3], device="cpu", compute_type="int8", cpu_threads=8)
seg, _ = m.transcribe(soxr.resample(a, sr, 16000), language="vi", word_timestamps=True, vad_filter=False)
json.dump([[x.word.strip(), round(float(x.start), 3), round(float(x.end), 3)] for s in seg for x in s.words],
          open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False)

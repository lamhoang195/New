"""Tách nội dung thành câu và gom câu thành các đoạn video."""
import re

MIN_CHARS = 40    # câu quá ngắn được ghép với câu bên cạnh cùng đoạn văn
MAX_CHARS = 280   # câu quá dài được cắt tại dấu phẩy, hai chấm, chấm phẩy
SENTENCE_GAP = 0.25
PARAGRAPH_GAP = 0.55


ABBREVIATIONS = {"tp", "ts", "ths", "gs", "pgs", "bs", "ks", "tx", "tt", "mr", "mrs", "ms", "dr", "st", "vs", "no"}


def _sentences(paragraph):
    """Ngắt sau . ! ? … khi phần tiếp theo mở đầu bằng chữ hoa hoặc số."""
    parts, start = [], 0
    for m in re.finditer(r"[.!?…]+[\"”’)]*\s+", paragraph):
        following = paragraph[m.end():].lstrip("\"“‘([")
        word = re.search(r"(\w*)$", paragraph[start:m.start()]).group(1).lower()
        if not following or not (following[0].isupper() or following[0].isdigit()):
            continue
        if word in ABBREVIATIONS and m.group().startswith("."):
            continue
        parts.append(paragraph[start:m.end()].strip())
        start = m.end()
    return parts + [paragraph[start:].strip()]


def _cut_long(sentence):
    if len(sentence) <= MAX_CHARS:
        return [sentence]
    parts, current = [], ""
    for piece in re.split(r"(?<=[,;:])\s+", sentence):
        while len(piece) > MAX_CHARS:  # không có dấu câu: cắt tại khoảng trắng
            cut = piece.rfind(" ", 0, MAX_CHARS)
            cut = cut if cut > 0 else MAX_CHARS
            if current:
                parts.append(current)
                current = ""
            parts.append(piece[:cut].strip())
            piece = piece[cut:].strip()
        if current and len(current) + len(piece) + 1 > MAX_CHARS:
            parts.append(current)
            current = piece
        else:
            current = f"{current} {piece}".strip()
    return parts + ([current] if current else [])


def split_sentences(text):
    """Trả về [(câu, khoảng nghỉ sau câu tính bằng giây)], giữ nguyên từng chữ."""
    result = []
    for paragraph in re.split(r"\n+", text.replace("\r", "").replace("\ufeff", "")):
        paragraph = re.sub(r"\s+", " ", paragraph).strip()
        if not re.search(r"\w", paragraph):
            continue
        raw = _sentences(paragraph)
        merged = []
        for sentence in raw:
            if merged and (len(merged[-1]) < MIN_CHARS or len(sentence) < MIN_CHARS) \
                    and len(merged[-1]) + len(sentence) < MAX_CHARS:
                merged[-1] += " " + sentence
            else:
                merged.append(sentence)
        pieces = [p for s in merged for p in _cut_long(s)]
        result += [(p, SENTENCE_GAP) for p in pieces[:-1]] + [(pieces[-1], PARAGRAPH_GAP)]
    return result


def group(durations, max_seconds):
    """Chia các câu liên tiếp thành ít đoạn nhất, độ dài các đoạn gần bằng nhau.

    Trả về [(câu đầu, câu cuối + 1)].
    """
    def pack(limit):
        groups, start, total = [], 0, 0.0
        for i, d in enumerate(durations):
            if i > start and total + d > limit:
                groups.append((start, i))
                start, total = i, 0.0
            total += d
        return groups + [(start, len(durations))]

    fewest = len(pack(max_seconds))
    low, high = max(durations), max(max_seconds, max(durations))
    for _ in range(40):  # tìm giới hạn nhỏ nhất vẫn giữ nguyên số đoạn
        mid = (low + high) / 2
        if len(pack(mid)) <= fewest:
            high = mid
        else:
            low = mid
    return pack(high)

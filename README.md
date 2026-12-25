# Module tạo video người dẫn

Đưa vào nội dung và một ảnh chân dung, nhận về video MP4 người trong ảnh đọc nội dung đó. Toàn bộ chạy trên server của bạn: VieNeu-TTS tạo giọng bằng CPU, InfiniteTalk tạo hình bằng 1 GPU.

## Chạy

```bash
# Trên server có GPU
git clone https://github.com/lamhoang195/New.git
cd New

# Đặt đúng một ảnh vào input/ và sửa input/noi-dung.txt, rồi:
bash run.sh --test     # chỉ làm câu đầu tiên, nên chạy trước
bash run.sh            # làm toàn bộ nội dung
```

Video nằm trong `output/`, nhật ký nằm trong `logs/`.

Lần đầu script tự cài thư viện và tải khoảng 93 GB model, cần 105 GB trống. Nếu bị ngắt giữa chừng, chạy lại đúng lệnh cũ: phần đã tải và các đoạn video đã xong được giữ lại.

`run.sh` tự mở tmux, tự bật môi trường conda `new` và tự tạo môi trường này nếu chưa có. Conda phải được cài sẵn, ví dụ `miniforge3` nằm cạnh thư mục dự án.

- Mất kết nối SSH: việc vẫn chạy. Đăng nhập lại, gõ `bash run.sh` để xem tiếp.
- Rời màn hình mà không dừng việc: bấm `Ctrl+B` rồi `D`. Dừng hẳn: `Ctrl+C`.
- Không muốn dùng tmux: `NO_TMUX=1 bash run.sh`

Dùng file khác: `bash run.sh bai-viet.txt anh.jpg`

## Yêu cầu

- Linux x86_64, glibc 2.28 trở lên, driver NVIDIA hỗ trợ CUDA 12.1 trở lên
- Khoảng 120 GB RAM trống cho mỗi GPU sử dụng khi nạp model (ước tính)
- Truy cập được PyPI, download.pytorch.org, Hugging Face và GitHub trong lần chạy đầu

## Ảnh

Ảnh nửa người, nhìn thẳng, đủ sáng, **thấy rõ hai bàn tay**, cạnh ngắn từ 480 điểm ảnh. Tỷ lệ khung hình và nền của video lấy theo ảnh. Chỉ dùng ảnh của người đã đồng ý.

## GPU

- Mặc định dùng 1 GPU. Module chỉ chọn GPU không có tiến trình nào và gần như không tốn VRAM.
- `MAX_GPUS=2 bash run.sh` cho phép dùng 2 GPU, mỗi GPU làm các đoạn khác nhau. Video chỉ có 1 đoạn thì vẫn dùng 1 GPU.
- Không bao giờ dùng quá 2 GPU. Không có GPU trống thì chờ.
- `ALLOWED_GPUS="0 1 6 7"` trong `config.env` giới hạn các GPU được phép chọn.
- Xem GPU đang trống: `python src/gpu.py`
- Chạy được trên card 40 GB và 80 GB. Model chiếm khoảng 35 GB; với card 40 GB, module tự giữ một phần model ở RAM. Cách này chậm hơn nhưng không giảm chất lượng.
- GPU báo lỗi bộ nhớ (ECC) chỉ được dùng khi không còn GPU nào khác, kèm cảnh báo. Kiểm tra bằng `nvidia-smi -q -i 7 -d ECC,ROW_REMAPPER`.

## Cấu hình

Sửa `config.env`: chế độ nhanh hay chất lượng cao, 480p hay 720p, giọng đọc, giọng mẫu của bạn, mô tả cử chỉ, nơi lưu model.

## Giấy phép

InfiniteTalk, Wan2.1, VieNeu-TTS và LoRA lightx2v dùng Apache 2.0; chinese-wav2vec2-base dùng MIT. Không thay LoRA bằng FusionX: tác giả FusionX không cho dùng thương mại.

Mọi video đều được gắn nhãn "Nội dung tạo bởi AI".

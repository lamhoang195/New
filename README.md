# Tạo video người dẫn từ văn bản và ảnh

Đưa vào nội dung và một ảnh chân dung, nhận về video MP4 người trong ảnh đọc nội dung đó. VieNeu tạo giọng đọc ngay trên máy, miễn phí; hình được tạo bằng một trong hai cách:

- **HeyGen Avatar 6** qua API, trả phí, không cần GPU: `run.bat` hoặc `run.sh`, xem ngay dưới đây.
- **InfiniteTalk** chạy trên GPU của server, không cần khóa API, ảnh không rời server: `run-local.sh`, xem [Chạy model trên server](#chạy-model-trên-server).

## Chuẩn bị HeyGen (một lần)

1. Cài Python 3.10 trở lên.
2. **HeyGen:** tạo khóa API tại [platform.heygen.com](https://platform.heygen.com) và nạp tiền vào ví API. Gói đăng ký trên web là ví khác, không dùng cho API.
3. Chép `.env.example` thành `.env`, điền khóa HeyGen vào. File này không được đưa lên git.

Lần chạy đầu tự cài thư viện và tải model VieNeu nếu máy chưa có.

## Chạy

Đặt đúng một ảnh vào `input/`, sửa `input/noi-dung.txt`, rồi:

| Việc | Windows | Linux, macOS |
| - | - | - |
| Nghe thử giọng đọc, chưa tạo video | `.\run --voice-only` | `bash run.sh --voice-only` |
| Video thử khoảng 8 giây | `.\run --test` | `bash run.sh --test` |
| Video đầy đủ | `.\run` | `bash run.sh` |
| Danh sách giọng | `.\run --voices` | `bash run.sh --voices` |

Kết quả nằm trong `output/`. Dùng file khác: `.\run bai-viet.txt anh.jpg`

- Mỗi lần chạy `--voice-only` tạo một bản đọc mới. Lần tạo video sau đó dùng đúng bản cuối cùng.
- Bị ngắt giữa chừng: chạy lại đúng lệnh cũ. Video đã đặt trên HeyGen được lấy về, không tạo và không trả tiền lần nữa.

## Chạy model trên server

Cần Linux x86_64 có GPU NVIDIA 40 GB trở lên (driver hỗ trợ CUDA 12.1), khoảng 105 GB đĩa trống cho model và khoảng 120 GB RAM trống cho mỗi GPU (ước tính). Đặt đúng một ảnh vào `input/`, sửa `input/noi-dung.txt`, rồi:

```bash
bash run-local.sh --test         # video thử vài giây, nên chạy trước
bash run-local.sh                # video đầy đủ
bash run-local.sh --voice-only   # chỉ nghe thử giọng đọc, không cần tải model hình
```

Script tự mở tmux, tự bật môi trường conda `new` (chưa có thì tạo, chưa có conda thì cài Miniforge vào thư mục dự án), tự cài thư viện, tự tải khoảng 93 GB model và tự chọn GPU trống.

- Mất kết nối SSH: việc vẫn chạy. Gõ lại `bash run-local.sh` để xem tiếp. Rời màn hình: `Ctrl+B` rồi `D`. Dừng hẳn: `Ctrl+C`.
- Bị ngắt giữa chừng: chạy lại đúng lệnh cũ. Phần đã tải và các đoạn đã xong được giữ lại.
- Chỉ dùng GPU không có tiến trình nào; không có thì chờ. Mặc định 1 GPU. `LOCAL_GPUS=2 bash run-local.sh` dùng 2 GPU để tạo các đoạn song song, có ích khi video dài hơn khoảng 40 giây.
- Các dòng `LOCAL_` trong `config.env` chỉnh độ nét, chế độ nhanh hay chất lượng cao, GPU được phép dùng và nơi lưu model.
- Video nằm trong `output/`, nhật ký nằm trong `logs/`.

InfiniteTalk, Wan2.1, VieNeu-TTS và LoRA lightx2v dùng Apache 2.0; chinese-wav2vec2-base dùng MIT.

## Chi phí HeyGen

Trước khi tạo video, chương trình in giá HeyGen báo cho tài khoản của bạn và dừng nếu giá vượt `MAX_COST_USD` (mặc định 20 USD).

| Khoản | Giá tham khảo, 25/12/2026 |
| - | - |
| Hình 2k | khoảng 0,145 USD/giây, tức 8,7 USD/phút |
| Hình 1080p | khoảng 0,10 USD/giây, tức 6 USD/phút |
| Giọng VieNeu | miễn phí |
| Giọng ElevenLabs, nếu dùng | 0,08 USD/1000 ký tự và gói từ 6 USD/tháng |

Giá hình lấy từ các đại lý bán lại, vì HeyGen chỉ hiện giá sau khi đăng nhập.

## Ảnh và nội dung

- Ảnh nửa người, nhìn thẳng, đủ sáng, **thấy rõ hai bàn tay**, cạnh ngắn từ 1080 điểm ảnh. Tỷ lệ khung hình của video lấy theo ảnh.
- Chỉ dùng ảnh và giọng của người đã đồng ý. HeyGen không kiểm tra việc này với ảnh, bạn tự chịu trách nhiệm.
- Khi dùng HeyGen, ảnh và file giọng đọc được gửi tới HeyGen. File tải lên HeyGen nằm lại trong tài khoản cho đến khi bạn xóa.
- Bỏ các ký hiệu không cần đọc như `[1]` khỏi nội dung.
- Nội dung dài hơn 8 phút (HeyGen) hoặc 40 giây (model trên server) được chia thành nhiều video rồi nối lại.

## Video ngang có bảng

`.\run input\deepseek --test` tạo video 16:9, người dẫn đứng bên phải và chỉ tay vào bảng bên trái. Mỗi video là một thư mục:

- `noi-dung.txt`: lời đọc. Viết số bằng chữ để đọc đúng.
- `bang.json`: nội dung bảng, theo mẫu so sánh số trước và số sau. `khi_truoc`, `khi_sau` là cụm từ trong lời đọc; đọc gần tới đó thì số hiện ra.
- Ảnh người, nếu khác ảnh trong `input/`. Ảnh phải có nền trắng.

Cần Chrome hoặc Edge để vẽ bảng. Cử chỉ sửa ở `BOARD_PROMPT` trong `config.env`. Chỉ sửa `bang.json` rồi chạy lại thì video HeyGen cũ trong `work/` được dùng lại, không trả tiền lần nữa. Chưa dùng được với `--local`.

## Giọng đọc

- Chọn giọng VieNeu bằng `VIENEU_VOICE` trong `config.env`. Có 25 giọng, mặc định là Mai Anh (nữ, miền Bắc, kiểu tin tức).
- Dùng giọng của bạn: đặt file thu âm 3-8 giây vào `input/` rồi ghi `VIENEU_VOICE=input/giong.wav`.
- Muốn đổi sang ElevenLabs: đặt `TTS=elevenlabs` và điền `ELEVENLABS_API_KEY` vào `.env`. Cần gói trả phí, vì tài khoản miễn phí không dùng được giọng trong Voice Library qua API. Khi đó nội dung cũng được gửi tới ElevenLabs.

## Cấu hình

Sửa `config.env`: giọng đọc, độ nét, mô tả cử chỉ, mức chi phí tối đa.

Mọi video đều được gắn nhãn "Nội dung tạo bởi AI".

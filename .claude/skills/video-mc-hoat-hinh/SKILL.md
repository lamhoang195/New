---
name: video-mc-hoat-hinh
description: Tạo video tin tức / giải thích tiếng Việt khổ ngang 1080p có MC hoạt hình nữ do Claude vẽ bằng code, đứng trong trường quay, nói khớp miệng và chỉ tay vào bảng (chữ, thẻ, danh sách, biểu đồ, số liệu, so sánh, ảnh), có phụ đề và nhạc nền. Miễn phí, chạy trên máy, không dùng HeyGen. Dùng skill này mỗi khi người dùng muốn làm video có MC, phóng viên, người dẫn chỉ bảng, video giải thích công nghệ, bản tin, "tạo video toàn bộ bằng claude", hoặc muốn sửa một video đã làm bằng skill này, kể cả khi họ chỉ đưa chủ đề hay đoạn văn mà không nhắc tên skill. Không dùng khi họ muốn người thật từ ảnh hoặc HeyGen (việc đó dùng run.bat của dự án).
---

# Video MC hoạt hình

Chỉ phải viết một file `kich-ban.json`. Script lo giọng đọc, mốc từng từ, khớp miệng, cử chỉ, bảng, phụ đề, nhạc và dựng hình. Bảng hiện và tay chỉ **theo từ được đọc** (`khi`), không theo giây, nên sửa lời không phải canh lại giờ.

MC là nhân vật hoạt hình. Nếu người dùng muốn trông như người thật, nói rõ là cách này không làm được.

## Các bước

1. Tạo thư mục, ví dụ `output/<ten-chu-de>/`, và viết `kich-ban.json`. Đọc [references/kich-ban.md](references/kich-ban.md) để biết các loại bảng; chép [mau/kich-ban.json](mau/kich-ban.json) làm điểm xuất phát.
2. Chạy từ gốc dự án, bằng Python có `vieneu` (đặt `PYTHONUTF8=1`):

   ```bash
   PY=.venv/Scripts/python; D=.claude/skills/video-mc-hoat-hinh/scripts/dung.py
   $PY $D output/<ten> giong    # đọc lời, in mốc và những chỗ Whisper nghe khác
   $PY $D output/<ten> xem      # ảnh xem trước: output/<ten>/xem.png
   $PY $D output/<ten> video    # output/<ten>/<ten>.mp4
   ```

3. **Mở `xem.png` và nhìn từng ô** trước khi dựng đủ, vì dựng đủ mất khoảng gấp đôi thời lượng video. Kiểm: tay có che chữ không, chữ có quá nhỏ hay ngắt dòng xấu không, số có đúng không. Xem kỹ một lúc cụ thể: `xem 7.8,9.3`.
4. Dựng `video`. Chạy nền hoặc đặt thời gian chờ tới 10 phút với video dài.
5. Báo người dùng đường dẫn, thời lượng, và những gì chưa kiểm được: Claude không nghe được giọng và không xem được chuyển động liên tục.

## Viết kịch bản cho hay

- Mở bằng ví dụ hoặc câu hỏi cụ thể trong 3 giây đầu, đừng chào hỏi. Kết bằng một câu người xem làm theo được.
- Câu ngắn, mỗi cảnh một ý, mỗi cảnh 4-9 giây. Khoảng 3,5-4 từ mỗi giây; video 30 giây cần chừng 90-110 từ.
- Bảng chỉ ghi từ khóa. Lời nói đã có trên phụ đề, chép lại cả câu lên bảng làm người xem phải đọc hai lần.
- Mục đầu tiên của cảnh nên bám vào một trong vài từ đầu câu (hoặc bỏ `khi`), kẻo bảng trống lâu.
- Đổi loại bảng giữa các cảnh. Chỉ tay 1-3 lần mỗi cảnh, vào đúng thứ đang nói.
- Số liệu phải có nguồn người dùng đưa hoặc đã tra được; ghi nguồn vào `ghi_chu`. Số tự đặt để minh họa thì ghi "số minh họa".
- Từ tiếng Anh, số, ký hiệu: viết `{chữ hiện|cách đọc}`, ví dụ `{ChatGPT|chát gi pi ti}`, `{62%|sáu mươi hai phần trăm}`.

## Khi Whisper nghe khác

Whisper cũng hay nghe nhầm, nên một chỗ lệch chưa chắc là đọc sai. Lệch dấu nhẹ (sãy/dãy) thường bỏ qua được. Nếu lệch hẳn từ, hoặc là từ quan trọng, đổi cách viết phần đọc trong `{hiện|đọc}` hoặc đổi từ khác, rồi chạy lại `giong`; câu không đổi được giữ nguyên.

## Tùy chỉnh

- Giọng (`giong`), độ trẻ (`cao_do`), màu áo, màu tóc: khai báo trong kịch bản.
- Nét mặt, kiểu tóc, dáng người: `assets/mc.js`. Trường quay, cử chỉ, máy quay: `assets/canh.js`. Sửa ở đây ảnh hưởng mọi video sau này; nếu chỉ một video cần khác thì hỏi người dùng trước.
- Hình minh họa mà các loại bảng có sẵn không làm được: viết `rieng.js` trong thư mục video (loại `tu_ve`).

## Cần có trên máy

`cau-hinh.json` ghi thư mục có `node_modules/playwright` (bắt buộc) và Python có `faster-whisper` (nên có; thiếu thì mốc từng từ chỉ là ước lượng và phát âm không được kiểm). Python chạy `dung.py` cần `vieneu`, `soundfile`, `numpy`, `imageio_ffmpeg`. Hai đường dẫn này trỏ tới dự án khác trên máy; nếu báo không thấy, sửa `cau-hinh.json`. Thư mục `lam-viec/` trong mỗi video là bộ nhớ đệm, xóa được.

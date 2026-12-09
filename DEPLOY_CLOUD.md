# Hướng dẫn đưa EPUB Reader lên Cloud (Render / Railway) & Cài thành App trên điện thoại + máy tính

Sau khi đưa lên Cloud, bạn có **1 link cố định vĩnh viễn** (dạng `https://epub-reader-xxxx.onrender.com`). Cả điện thoại và máy tính mở cùng link này, đăng nhập bằng mã PIN và **cài thành ứng dụng (PWA)** để dùng và đồng bộ mọi lúc mọi nơi — kể cả khi tắt máy tính ở nhà.

## Bước 1: Đưa thư mục `D:\EpubReader` lên GitHub
1. Tạo 1 repository **Private** trên GitHub (ví dụ `my-epub-reader`).
2. Mở Terminal/PowerShell trong `D:\EpubReader` và chạy:
   ```powershell
   git init
   git add .
   git commit -m "EPUB Reader Cloud + PWA"
   git branch -M main
   git remote add origin https://github.com/<ten-cua-ban>/my-epub-reader.git
   git push -u origin main
   ```
   *(Thư mục `books/` đã chứa sẵn `Toan_Chuc_Phap_Su.epub` để tự động có truyện ngay khi lên Cloud; còn `data/` và `bin/` đã được `.gitignore` loại trừ.)*

## Bước 2: Deploy miễn phí lên Render.com (hoặc Railway)
1. Đăng nhập [render.com](https://render.com) bằng tài khoản GitHub.
2. Chọn **New + → Blueprint** (hoặc **Web Service**), chọn repo `my-epub-reader`.
3. Render tự đọc file `render.yaml`. Vào mục **Environment Variables**, sửa giá trị `EPUB_PIN` từ `123456` thành mã PIN riêng của bạn.
4. Bấm **Apply / Deploy** và đợi khoảng 1–2 phút để nhận link `https://...onrender.com`.

> **Lưu ý gói miễn phí của Render:** Khi không có người dùng khoảng 15 phút, server sẽ ngủ (lần mở lại đầu tiên đợi ~20–30 giây) và ổ đĩa tạm trên gói Free sẽ reset nếu redeploy. Nếu muốn lưu tiến độ vĩnh viễn qua mọi lần redeploy, có thể gắn thêm Persistent Disk (mount `/data` và đặt `EPUB_DATA_DIR=/data`) hoặc dùng Railway.

## Bước 3: Cài thành ứng dụng (PWA) trên điện thoại & máy tính
- **Trên Android (Chrome):** Mở link Render -> nhập PIN -> bấm nút **📲 Cài thành App** (hoặc menu `⋮` → **Cài đặt ứng dụng**).
- **Trên iPhone (Safari):** Mở link Render -> nhập PIN -> bấm nút **Chia sẻ (Share)** → **Thêm vào Màn hình chính (Add to Home Screen)**.
- **Trên Windows (Chrome / Edge):** Mở link Render -> bấm biểu tượng **Cài đặt** ở thanh địa chỉ → app sẽ có icon riêng trên Desktop/Start Menu, đồng bộ tiến độ đọc 100% với điện thoại!

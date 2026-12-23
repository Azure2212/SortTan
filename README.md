# Sắp xếp & đổi tên file RAW (web)

Trang web tĩnh (host trên GitHub Pages), dùng Google Drive **của chính người dùng** để lưu file.
Chạy hoàn toàn trong trình duyệt, không có server. Ai có link đều dùng được bằng tài khoản Google của mình.

- `index.html`: giao diện + upload lên Drive + đổi tên trên Drive
- `core.js`: đọc giờ chụp EXIF, sắp xếp, đặt tên (port từ `sap_xep_raw_mac.py`)

## Cách hoạt động

1. Người dùng đăng nhập Google. Trang tự tạo thư mục **"SortTan RAW"** trong Drive của họ; có thể tạo thêm thư mục con cho từng đợt ảnh.
2. Chọn file RAW. Trình duyệt **đọc 4 MB đầu của từng file trên máy** để lấy giờ chụp,
   rồi upload lên Drive (chia khúc 16 MB, tự nối lại khi rớt mạng). Giờ chụp được lưu kèm file trên Drive.
3. Bảng xem trước hiện thứ tự theo giờ chụp. Bấm **ĐỔI TÊN** thì tên được đổi ngay trên Drive.
   **Hoàn tác** trả lại tên cũ. Nhật ký lưu trong file `_nhat_ky_doi_ten.json` ngay trong thư mục đó.

Trang chỉ xin quyền `drive.file`: chỉ thấy và sửa file **do chính trang này tạo**, không đọc được phần còn lại của Drive.
Dung lượng file tính vào Drive của người dùng (tài khoản miễn phí có 15 GB).

## Cấu hình Google (chủ trang làm một lần, khoảng 10 phút)

1. Vào <https://console.cloud.google.com/projectcreate>, tạo project `SortTan`.
2. Bật **Google Drive API**: <https://console.cloud.google.com/apis/library/drive.googleapis.com> → **Enable**.
3. **Google Auth platform** (<https://console.cloud.google.com/auth/overview>) → **Get started**:
   App name `SortTan`, email hỗ trợ, Audience **External**, email liên hệ.
4. Mục **Data Access** → **Add or remove scopes** → chọn **`.../auth/drive.file`** (Per-file access) → Save.
   Chỉ chọn scope này; không thêm scope `drive` (loại đó phải qua xác minh của Google).
5. Mục **Clients** → **Create client** → **Web application**:
   - **Authorized JavaScript origins**: `https://azure2212.github.io` (chỉ origin, không có `/SortTan`, không có dấu `/` cuối).
     Thử trên máy thì thêm `http://localhost:8000`.
   - Để trống Redirect URIs. Copy **Client ID**.
6. Dán Client ID vào `CONFIG.CLIENT_ID` đầu phần `<script>` trong `index.html`, commit và push.
   (Client ID công khai được. Trang này không dùng Client secret, **đừng** đưa nó vào repo.)
7. Mục **Audience** → **Publish app** (chuyển từ Testing sang **In production**) để mọi người đăng nhập được,
   không giới hạn Test users. Vì chỉ dùng scope `drive.file` (loại không nhạy cảm), thường không phải gửi Google xác minh.
   Nếu app còn ở Testing, chỉ các email trong Test users đăng nhập được, và phiên hết hạn sau 7 ngày.

## Đưa lên GitHub Pages

Repo: <https://github.com/Azure2212/SortTan>. Vào **Settings → Pages → Deploy from a branch → `main` / root**.
Trang ở `https://azure2212.github.io/SortTan/`.

Thử trên máy: mở terminal trong thư mục này, chạy `python -m http.server 8000`, mở <http://localhost:8000>.
(Không double-click `index.html`: đăng nhập Google không chạy với `file://`.)

## Khác với bản Python

- Không có ExifTool: chỉ đọc EXIF trực tiếp từ 4 MB đầu. Máy ảnh lạ có thể rơi về "Ngày sửa file".
  Cột **Nguồn giờ** cho biết từng file lấy giờ từ đâu, nên liếc qua trước khi bấm đổi tên.
- Drive cho phép hai file trùng tên trong một thư mục nên không cần bước đổi tên hai lần qua tên tạm.
- Mọi thao tác chỉ ảnh hưởng thư mục đang chọn; nên dùng một thư mục con cho mỗi đợt ảnh.
- Chỉ đổi tên được file do trang này upload. File kéo thẳng vào Drive bằng cách khác sẽ không hiện ra
  (giới hạn của quyền `drive.file`).

## Đã kiểm tra gì

- Bộ đọc giờ chụp (`core.js`) cho kết quả giống hệt bản Python trên 8 file giả (EXIF little/big-endian, giờ lẻ giây, khối hỏng, giờ không hợp lệ, không có EXIF).
- Toàn bộ luồng (đăng nhập, tự tạo thư mục, upload chia khúc có đứt mạng giữa chừng, đọc giờ, đổi tên, hoàn tác) chạy đúng với một Drive giả trong bộ nhớ.
- **Chưa thử với Google Drive thật**, vì cần Client ID. Lần đầu hãy thử với 3 đến 5 file nhỏ trước khi up cả đợt lớn.

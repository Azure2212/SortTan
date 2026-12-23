# Sắp xếp & đổi tên file RAW (web)

Trang web tĩnh (host trên GitHub Pages), lưu file trên Google Drive.
Chạy hoàn toàn trong trình duyệt, không có server.

- `index.html`: giao diện + upload lên Drive + đổi tên trên Drive
- `core.js`: đọc giờ chụp EXIF, sắp xếp, đặt tên (port từ `sap_xep_raw_mac.py`)

## Cách hoạt động

1. Bạn của bạn đăng nhập Google, chọn thư mục con trên Drive (hoặc tạo mới).
2. Chọn file RAW. Trình duyệt **đọc 4 MB đầu của từng file trên máy** để lấy giờ chụp,
   rồi upload lên Drive (chia khúc 16 MB, tự nối lại khi rớt mạng). Giờ chụp được lưu kèm file trên Drive.
3. Bảng xem trước hiện thứ tự theo giờ chụp. Bấm **ĐỔI TÊN** thì tên được đổi ngay trên Drive.
   **Hoàn tác** trả lại tên cũ. Nhật ký lưu trong file `_nhat_ky_doi_ten.json` ngay trong thư mục đó.

File không được upload qua trang này (kéo thẳng vào Drive) vẫn dùng được, nhưng trang phải tải 4 MB đầu mỗi file về để đọc giờ.

## Cấu hình Google (làm một lần, khoảng 10 phút)

1. Vào <https://console.cloud.google.com/>, tạo project mới.
2. **APIs & Services → Library**: bật **Google Drive API**.
3. **APIs & Services → OAuth consent screen** (hoặc *Google Auth platform*):
   - User type: **External**, để ở trạng thái **Testing**.
   - Thêm scope `.../auth/drive`.
   - Mục **Test users**: thêm email Google của **bạn** và của **bạn của bạn**. Người không có trong danh sách sẽ không đăng nhập được.
4. **Credentials → Create credentials → OAuth client ID**, loại **Web application**:
   - **Authorized JavaScript origins**: `https://<tên-github>.github.io` (chỉ phần origin, không có đường dẫn).
     Muốn thử trên máy: thêm `http://localhost:8000`.
   - Không cần Redirect URI.
5. Copy **Client ID**, dán vào `CONFIG.CLIENT_ID` ở đầu phần `<script>` trong `index.html`.
   (Client ID công khai được. **Không** đưa Client secret vào repo, trang này không dùng nó.)

Ghi chú về chế độ Testing: lúc đăng nhập Google sẽ hiện "Google hasn't verified this app", chọn **Advanced → Go to ... (unsafe)**.
Đăng nhập hết hạn sau khoảng 7 ngày, lúc đó chỉ cần đăng nhập lại. Scope `drive` là loại "restricted";
đây là dùng riêng cho hai người nên không cần gửi Google xác minh.

## Chia sẻ thư mục Drive

Thư mục `https://drive.google.com/drive/folders/1WnoQZI6rSM12cJ2u2ejLEaLA8zaPjRA2` phải được chia sẻ cho bạn của bạn
ở quyền **Người chỉnh sửa (Editor)**, bằng đúng email đã thêm vào Test users. Link "ai có link đều xem được" thì chưa đủ.
Nếu thư mục này khác, sửa `CONFIG.ROOT_FOLDER_ID`.

## Đưa lên GitHub Pages

1. Tạo repo (public thì Pages miễn phí), đưa 3 file này vào thư mục gốc.
2. **Settings → Pages → Deploy from a branch → `main` / root**.
3. Trang sẽ ở `https://<tên-github>.github.io/<tên-repo>/`. Gửi link này cho bạn.

Thử trên máy trước khi đẩy lên: mở terminal trong thư mục này, chạy `python -m http.server 8000`, mở <http://localhost:8000>.
(Không mở bằng cách double-click file `index.html`, vì đăng nhập Google không chạy với `file://`.)

## Khác với bản Python

- Không có ExifTool: chỉ đọc EXIF trực tiếp từ 4 MB đầu như nhánh còn lại của bản Python.
  Máy ảnh lạ có thể rơi về "Ngày sửa file". Cột **Nguồn giờ** cho biết từng file lấy giờ từ đâu, nên hãy liếc qua trước khi bấm đổi tên.
- Drive cho phép hai file trùng tên trong một thư mục nên không cần bước đổi tên hai lần qua tên tạm.
- Mọi thao tác chỉ ảnh hưởng thư mục đang chọn, nên dùng một thư mục con cho mỗi đợt ảnh.

## Đã kiểm tra gì

- Bộ đọc giờ chụp (`core.js`) cho kết quả giống hệt bản Python trên 8 file giả (EXIF little/big-endian, giờ lẻ giây, khối hỏng, giờ không hợp lệ, không có EXIF).
- Toàn bộ luồng (đăng nhập, tạo thư mục, upload chia khúc có đứt mạng giữa chừng, đọc giờ, đổi tên, hoàn tác) chạy đúng với một Drive giả trong bộ nhớ.
- **Chưa thử với Google Drive thật**, vì cần Client ID của bạn. Lần đầu hãy thử với 3 đến 5 file nhỏ trước khi up cả đợt lớn.

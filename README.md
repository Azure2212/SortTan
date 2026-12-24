# Sắp xếp & đổi tên ảnh RAW cho buổi chụp nhiều máy

> **Có hai cách dùng.** **App máy tính** (Windows/Mac, không cần mạng, không cần Google Cloud): xem [desktop/README.md](desktop/README.md). **Trang web upload lên Google Drive** (cần tạo Client ID Google Cloud, chưa cấu hình): nằm ở `/app/`, mô tả ở phần còn lại của tài liệu này.
>
> Trang chủ của website <https://azure2212.github.io/SortTan/> là bản hướng dẫn dùng app máy tính, có link tải các file zip.

Một buổi chụp có nhiều thợ, mỗi người một máy; ảnh đổ chung vào một thư mục nên bị lộn xộn.
Trang này cho cả nhóm upload vào **một thư mục Google Drive chung**, sắp xếp mọi ảnh theo giờ chụp
(xen kẽ đúng giữa các máy), đổi tên `Tên_0001, Tên_0002...`, rồi tải zip về.

Trang web tĩnh trên GitHub Pages, chạy hoàn toàn trong trình duyệt, không có server.

- `app/index.html`: giao diện, upload lên Drive, đổi tên trên Drive, tải zip
- `app/core.js`: đọc giờ chụp + tên máy từ EXIF, ghép file, sắp xếp, đặt tên, ghi zip (port từ `sap_xep_raw_mac.py`)

## Cách dùng (cho cả nhóm)

1. Mở trang, **Đăng nhập Google**. Chọn thư mục của buổi chụp (hoặc **+ Thư mục mới**). Cả nhóm chọn **cùng một thư mục**.
2. **Upload**: kéo thả file RAW (và JPG/XMP kèm theo) của máy mình. Trình duyệt đọc 4 MB đầu của từng file ngay trên máy
   để lấy giờ chụp và tên máy, rồi upload (chia khúc 16 MB, tự nối lại khi rớt mạng). Nhiều người upload cùng lúc được.
3. **Kiểm tra đồng hồ các máy**: mục "Máy ảnh trong thư mục" liệt kê từng máy (kèm tên người upload). Nếu đồng hồ máy B chậm
   hơn máy A 2 phút 10 giây, nhập `+2:10` cho máy B. Độ lệch lưu trong thư mục, cả nhóm dùng chung.
   Mẹo: chụp cùng một khoảnh khắc (ví dụ đồng hồ treo tường) bằng mọi máy, rồi so giờ trong bảng.
4. **ĐỔI TÊN** (làm sau khi mọi người upload xong, vì thêm ảnh sau sẽ làm số thứ tự dịch). Có **Hoàn tác**.
5. **Tải zip về máy** (Chrome/Edge máy tính), hoặc mở thư mục trên Drive rồi bấm Download.

## Cách ghép file

- Mỗi file RAW là một ảnh. JPG/HEIC/HIF kèm theo đi cùng RAW **cùng tên và cùng giờ chụp (lệch tối đa 2 giây)**.
  Hai máy cùng có `IMG_0001` thì mỗi JPG vẫn về đúng RAW của máy mình.
- Ảnh **chỉ có JPG** (không có RAW) vẫn được sắp xếp và đổi tên như một ảnh riêng.
- `.xmp` đi theo RAW cùng tên.

## Cấu hình Google (chủ trang làm một lần, khoảng 10 phút)

1. <https://console.cloud.google.com/projectcreate>: tạo project `SortTan`.
2. Bật **Google Drive API**: <https://console.cloud.google.com/apis/library/drive.googleapis.com> → **Enable**.
3. **Google Auth platform** (<https://console.cloud.google.com/auth/overview>) → **Get started**:
   App name `SortTan`, email hỗ trợ, Audience **External**, email liên hệ.
4. Mục **Data Access** → **Add or remove scopes** → chọn **`.../auth/drive`** → Save.
   (Cần scope này vì cả nhóm phải thấy và đổi tên file của nhau trong thư mục chung. `drive.file` không đủ.)
5. Mục **Audience**: để **Testing**, bấm **Add users** và thêm **email Google của từng thợ chụp** (tối đa 100 người).
6. Mục **Clients** → **Create client** → **Web application**:
   - **Authorized JavaScript origins**: `https://azure2212.github.io` (chỉ origin, không `/SortTan`, không `/` cuối).
     Thử trên máy thì thêm `http://localhost:8000`.
   - Để trống Redirect URIs. Copy **Client ID**.
7. Dán Client ID vào `CONFIG.CLIENT_ID` đầu phần `<script>` trong `app/index.html`, commit, push.
   (Client ID công khai được. Trang không dùng Client secret, **đừng** đưa nó vào repo.)
8. **Chia sẻ thư mục Drive** (`CONFIG.ROOT_FOLDER_ID`) cho từng thợ chụp ở quyền **Người chỉnh sửa (Editor)**, đúng email đã thêm ở bước 5.
   Link "ai có link" chỉ-xem thì chưa upload được.

Lần đăng nhập đầu Google hiện "Google hasn't verified this app": chọn **Advanced → Go to SortTan (unsafe)**.
Cảnh báo này bình thường vì app ở chế độ Testing và dùng riêng cho nhóm. Phiên đăng nhập hết hạn sau khoảng 7 ngày; đăng nhập lại là xong.
Không bấm "Publish app": scope `drive` thuộc loại "restricted", Google sẽ đòi xác minh bảo mật rất tốn công.

## Đưa lên GitHub Pages

Repo: <https://github.com/Azure2212/SortTan>. **Settings → Pages → Deploy from a branch → `main` / root**.
Trang chủ (`index.html`) là bản hướng dẫn app máy tính. Trang web upload nằm ở `https://azure2212.github.io/SortTan/app/` (file `app/index.html` và `app/core.js`).

Thử trên máy: `python -m http.server 8000` trong thư mục này, mở <http://localhost:8000/app/>
(không double-click `index.html`: đăng nhập Google không chạy với `file://`).

## Lưu ý

- **Dung lượng**: file thuộc về tài khoản của **người upload** và tính vào Drive của họ (tài khoản miễn phí 15 GB),
  không tính vào Drive của chủ thư mục.
- **Cùng lúc**: nếu hai người bấm ĐỔI TÊN cùng lúc thì kết quả có thể lẫn. Hãy để một người bấm, sau khi mọi người upload xong.
- **Zip**: không nén (RAW không nén được), ghi thẳng xuống ổ đĩa nên không tốn RAM, hỗ trợ tổng dung lượng trên 4 GB (zip64).
  Một file đơn lẻ không được lớn hơn 4 GB. Zip trên 4 GB có thể Archive Utility của Mac không mở được; dùng The Unarchiver hoặc Keka.
  Nội dung zip là tên **hiện tại** trên Drive, nên bấm ĐỔI TÊN trước.
- **Không có ExifTool**: chỉ đọc EXIF trực tiếp từ 4 MB đầu. Máy ảnh lạ có thể rơi về "Ngày sửa file";
  cột **Nguồn giờ** cho biết từng file lấy giờ từ đâu.
- Drive cho phép hai file trùng tên trong một thư mục, nên không cần đổi tên hai bước qua tên tạm.

## Đã kiểm tra gì

- Bộ đọc giờ chụp cho kết quả giống hệt bản Python trên 8 file giả (EXIF little/big-endian, giờ lẻ giây, khối hỏng, giờ không hợp lệ, không có EXIF).
- Bộ ghi zip: Python `zipfile` mở và kiểm tra CRC đúng cả đường thường lẫn đường zip64 (ép ngưỡng nhỏ để thử).
- Toàn bộ luồng với một Drive giả: đăng nhập, upload chia khúc có đứt mạng, hai thợ chụp hai máy, JPG trùng tên IMG_0001,
  độ lệch giờ lưu/nạp lại, đổi tên, hoàn tác, tải zip.
- **Chưa thử với Google Drive thật**, vì cần Client ID. Lần đầu hãy thử 3 đến 5 file nhỏ với 2 tài khoản trước khi dùng cho buổi chụp thật.

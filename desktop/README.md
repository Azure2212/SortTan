# App máy tính: Sắp xếp & đổi tên ảnh RAW

Chạy ngay trên máy (Windows hoặc Mac), **không cần mạng, không cần đăng nhập Google, không cần Google Cloud**.
Chọn một thư mục chứa ảnh của cả nhóm, app đọc giờ chụp của từng ảnh, sắp xếp xen kẽ giữa các máy
và đổi tên `Tên_0001, Tên_0002...`. Có hoàn tác, chỉnh đồng hồ lệch giữa các máy, và nén zip.

## Tải về

Vào trang **Releases** của repo (<https://github.com/Azure2212/SortTan/releases>) và tải đúng bản:

| Máy | File |
|---|---|
| Windows | `SapXepRAW-windows.zip` |
| Mac chip Apple (M1, M2, M3, M4) | `SapXepRAW-mac-AppleSilicon.zip` |
| Mac chip Intel | `SapXepRAW-mac-Intel.zip` |

Không biết Mac chip gì: bấm biểu tượng quả táo ở góc trái trên cùng → **About This Mac**. Ghi "Chip Apple M..." là Apple Silicon; ghi "Processor Intel..." là Intel.

## Mở lần đầu

App chưa có chữ ký trả phí của Microsoft/Apple, nên lần đầu mở hệ điều hành sẽ cảnh báo. Chỉ cần làm một lần:

- **Windows**: giải nén, chạy `SapXepRAW.exe`. Nếu hiện "Windows protected your PC": bấm **More info → Run anyway**.
- **Mac**: giải nén, kéo `SapXepRAW.app` vào thư mục Applications. Mở lần đầu bằng **chuột phải vào app → Open → Open** (đừng double-click lần đầu).
  Nếu không có nút Open (macOS mới): vào **System Settings → Privacy & Security**, kéo xuống mục Security, bấm **Open Anyway** cạnh dòng "SapXepRAW was blocked", nhập mật khẩu Mac.
  Nếu Mac báo app "bị hỏng", mở Terminal và chạy: `xattr -cr /Applications/SapXepRAW.app` rồi mở lại.

Có sẵn bản hướng dẫn từng bước cho người dùng cuối (HTML, có ảnh chụp màn hình) kèm theo các file zip.

## Cách dùng cho buổi chụp nhiều máy

1. Gom ảnh của tất cả thợ chụp về **một thư mục** (ví dụ thư mục Google Drive chung được đồng bộ về máy bằng *Drive for Desktop*;
   chọn chế độ **Mirror files** để ảnh nằm sẵn trên máy). Mỗi thợ có thể bỏ ảnh vào thư mục con riêng; khi đó tick **Gồm cả thư mục con**.
2. Mở app, **Chọn thư mục...**. App đọc giờ chụp và tên máy của từng ảnh.
3. Xem bảng **Máy ảnh**. Nếu đồng hồ các máy lệch nhau, bấm chọn máy bị lệch, nhập độ lệch (ví dụ `+2:10` cho máy chậm 2 phút 10 giây), bấm **Áp dụng**.
   Độ lệch lưu trong thư mục (`_do_lech_gio.json`) nên cả nhóm dùng chung.
   Mẹo: chụp một khoảnh khắc chung (đồng hồ treo tường) bằng mọi máy rồi so giờ trong bảng.
4. Kiểm tra bảng xem trước, rồi **ĐỔI TÊN**. Muốn quay lại thì bấm **Hoàn tác**.
5. **Nén zip...** để gom cả thư mục thành một file zip (không nén lại, nên rất nhanh; hỗ trợ zip lớn hơn 4 GB).
   Zip chứa tên file hiện tại, nên đổi tên trước rồi mới nén.

## Cách ghép file

- Mỗi file RAW là một ảnh. JPG/HEIC/HIF đi cùng RAW **cùng tên, cùng thư mục và cùng giờ chụp (lệch tối đa 2 giây)**.
- Ảnh **chỉ có JPG** vẫn được sắp xếp và đổi tên. `.xmp` đi theo RAW cùng tên.
- Có cài [ExifTool](https://exiftool.org/) thì app dùng nó làm dự phòng cho máy ảnh lạ mà app không tự đọc được.

## Tự build

Cần Python 3.10+ có tkinter. `python desktop/selftest.py` để chạy kiểm tra lõi, `python desktop/app.py` để mở app.
Bản đóng gói được GitHub Actions build tự động (`.github/workflows/build-desktop.yml`).

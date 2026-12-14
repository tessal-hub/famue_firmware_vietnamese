# Famue D53 – Bản Việt hóa, Giao diện mới & Debloat

Bộ công cụ Việt hóa giao diện, làm mới màn hình chính và tinh gọn (debloat) firmware cho máy nghe nhạc **Famue D53** (SoC `Actions ATJ2158` / Cortex-M4, SPI NOR 4MB + Ext NOR 4MB).

> **Lưu ý pháp lý & an toàn:** Repository này **không** chứa firmware, dump flash hay font bản quyền của hãng (đã `.gitignore`). Mọi thao tác đều chạy trên bản dump từ chính thiết bị của bạn. **Luôn giữ bản sao lưu `*.bak` và không bao giờ ghi đè vùng `0x000000..0x014000` (bootloader/param/recovery).**

---

## Tính năng chính

1. **Việt hóa giao diện đầy đủ + Font tiếng Việt có dấu**
   - Bổ sung bộ font có dấu tiếng Việt cho phân vùng `/EXNOR:A` (`build_flash_vi.py`).
   - Dịch toàn bộ chuỗi giao diện hệ thống sang tiếng Việt trong slot ngôn ngữ `zht` (`common.zht`, `launcher.zht`, `music.zht`, `ebook.zht`, `tools.zht`, `bt_app.zht`, `radio.zht`, `record.zht`, `study.zht`, `popup.zht`...).
2. **Giao diện màn hình chính mới (sắc nét, ổn định 100% RAM gốc)**
   - Thiết kế lại nền thẻ ứng dụng `PIC1` (`240×360`, 1-bit độ tương phản cao, nén `liblz4-HC` mức 12 vừa khít slot gốc `≤ 2,537 B`, giữ nguyên kích thước `launcher.res = 10,708 B` và RAM `pool 0` chuẩn gốc).
   - Bố cục gọn gàng: 2 thẻ nổi bật (**Nghe nhạc**, **Từ điển**) + **Đồng hồ** + lưới 8 ứng dụng (**Công cụ**, **Đọc sách**, **Tệp tin**, **Bluetooth**, **Ghi âm**, **Báo thức**, **Đài FM**, **Cài đặt**).

![Xem trước màn hình chính tiếng Việt](docs/home_preview.png)

3. **Debloat (tinh gọn hệ thống)**
   - Xóa **284 file ngôn ngữ dư thừa** trong `SDFS_K` (`385 → 101` file, giảm dung lượng từ `819 KB → 348 KB`).
   - Rút gọn menu **Cài đặt → Ngôn ngữ** trong `APP` chỉ còn 3 lựa chọn gọn nhẹ: **English**, **Tiếng Việt**, **简体中文**.
   - Nới ngưỡng kiểm tra dung lượng trống khi cập nhật thư viện (`9MB → 0MB`) để máy quét nhạc/sách bình thường ngay cả khi thẻ nhớ gần đầy.
   - Giữ **100% mã nguồn ứng dụng gốc** (không chèn app custom, không ghi đè vùng mã) → hoạt động mượt mà, không treo máy.

---

## Yêu cầu công cụ

- Linux + Python 3 + `Pillow` + `liblz4.so.1`
- Môi trường `~/adfu-venv` đã cài `actions_adfu` & `pyusb`
- Quyền `sudo` để giao tiếp USB (`10d6:b00b` MSC / `10d6:10d6` ADFU)

---

## Hướng dẫn nhanh

### Bước 1: Dump & sao lưu firmware gốc từ máy
Cắm Famue D53 qua USB, chuyển vào chế độ ADFU (`10d6:10d6`) và sao lưu toàn bộ flash trước khi chỉnh sửa:
```bash
sudo ~/adfu-venv/bin/python -m actions_adfu.cli switch --wait 15
lsusb | grep 10d6   # phải thấy 10d6:10d6
sudo ~/adfu-venv/bin/python dump_bf01_flash.py
```
Đảm bảo đã có các bản backup `bf01_stock_4mb.bin.bak` và `bf01_ext_nor_4mb.bin.bak` cùng các bản plaintext `bf01_app_plain.bin`, `bf01_sdfs_k_plain.bin`.

### Bước 2: Cài font tiếng Việt & bản dịch cơ sở (`EXT_NOR` + `SDFS_K`)
```bash
sudo ~/adfu-venv/bin/python build_flash_vi.py
```

### Bước 3: Dựng bản `APP v2` (debloat) và `SDFS_K v2` (giao diện mới + debloat)
```bash
python3 custom_fw/build_app_v2.py
python3 custom_fw/build_home_sdfs.py
~/adfu-venv/bin/python custom_fw/flash_v2.py --dry-check
```

### Bước 4: Nạp vào thiết bị (tự động chuyển MSC → ADFU + xác minh 100% SHA256 XIP + tự reboot)
```bash
sudo ~/adfu-venv/bin/python custom_fw/flash_v2.py
```
Tùy chọn nạp lẻ:
- Chỉ nạp giao diện/ngôn ngữ: `sudo ~/adfu-venv/bin/python custom_fw/flash_v2.py --sdfs-only`
- Chỉ nạp `APP`: `sudo ~/adfu-venv/bin/python custom_fw/flash_v2.py --app-only`
- Khôi phục `APP` gốc 100%: `sudo ~/adfu-venv/bin/python custom_fw/flash_v2.py --app-only --app-file bf01_app_plain.bin`

Sau khi máy khởi động lại, vào **Cài đặt → Ngôn ngữ → Tiếng Việt**.

---

## Cấu trúc các script chính

| File | Vai trò |
|---|---|
| `custom_fw/build_app_v2.py` | Dựng `bf01_app_v2.bin` (giữ 100% ổn định gốc + debloat menu 3 ngôn ngữ + nới ngưỡng quét thư viện) |
| `custom_fw/build_home_sdfs.py` | Dựng `bf01_sdfs_k_v2.bin` (giao diện Home 1-bit `liblz4-HC` mới + chuỗi Việt hóa + debloat 284 file ngôn ngữ) |
| `custom_fw/flash_v2.py` | Công cụ nạp an toàn (chặn ghi `< 0x014000`), ghi PIO mã hóa 32B, xác minh SHA256 qua XIP slot 7 và tự khởi động lại |
| `build_flash_vi.py` | Bộ từ điển dịch `VI_MAP`, dựng font tiếng Việt `/EXNOR:A` và gói ngôn ngữ cơ sở |
| `dump_bf01_flash.py` | Đọc thông tin chip và dump flash qua ADFU |
| `strings_eng.json` | Danh sách chuỗi UI tiếng Anh gốc trích xuất từ thiết bị |

---

## Ghi chú kỹ thuật (Reverse Engineering)

- **Bản đồ phân vùng NOR nội (4MB)**:
  - `0x000000..0x014000`: `mbrec` / `param` / `recovery` (**tuyệt đối không ghi đè**)
  - `0x014000` (`0x19C000` B): `fw0_sys` (`APP`, map XIP tại `0x10000000`)
  - `0x1B0000` (`0x182000` B): `fw0_sdfs`
  - `0x337000` (`0x0C8000` B): `fw0_sdfs` id=20 (`/NOR:K/` — tài nguyên UI & ngôn ngữ)
- **Ghi flash mã hóa**: Dùng `adfus_u.bin` với ghi PIO từng chunk 32 byte + xác minh giải mã phần cứng qua cửa sổ XIP slot 7 (`0x10200000`), luôn khôi phục thanh ghi cache/CMU/RMU sau khi đọc.
- **Định dạng `launcher.res`**: Ảnh `PIC1` dùng giải nén `LZ4_decompress_safe` chuẩn (`MFLIMIT=12`, `LASTLITERALS=5`) và bắt buộc giữ kích thước `launcher.res` cố định `10,708 B` để tránh lỗi giải mã trên firmware gốc.

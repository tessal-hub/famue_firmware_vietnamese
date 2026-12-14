# Famue BF01 – Bản Việt hóa, Giao diện mới & Debloat

Bộ công cụ Việt hóa giao diện, làm mới màn hình chính và tinh gọn (debloat) firmware cho máy nghe nhạc **Famue BF01** (SoC `Actions ATJ2158` / Cortex-M4, SPI NOR nội 4MB + Ext NOR 4MB).

> [!CAUTION]
> **CẢNH BÁO QUAN TRỌNG – ĐỌC KỸ TRƯỚC KHI THỰC HIỆN:**
> - **Nguy cơ hỏng máy (brick):** Can thiệp và ghi trực tiếp lên chip nhớ SPI NOR có thể làm máy **không khởi động được** nếu lỏng cáp USB, mất nguồn giữa chừng, sai phiên bản phần cứng hoặc ghi sai địa chỉ.
> - **Chỉ dùng đúng thiết bị:** Chỉ áp dụng cho **Famue BF01** dùng SoC `Actions ATJ2158` (SPI NOR nội 4MB + Ext NOR 4MB). **Tuyệt đối không nạp** cho model khác hoặc phần cứng khác revision.
> - **Bắt buộc sao lưu trước:** Luôn dump và cất giữ an toàn 2 file sao lưu gốc (`bf01_stock_4mb.bin.bak` và `bf01_ext_nor_4mb.bin.bak`) trước khi thực hiện bất kỳ lệnh ghi nào.
> - **Vùng cấm ghi:** Tuyệt đối không xóa/ghi vào vùng `0x000000..0x014000` (`mbrec` / `param` / `recovery`).
> - **Miễn trừ trách nhiệm & pháp lý:** Đây là dự án cộng đồng/nghiên cứu cá nhân, **không có bất kỳ bảo hành nào** — bạn tự chịu hoàn toàn trách nhiệm khi thao tác trên thiết bị của mình. Repository **không** chứa firmware, dump flash hay font bản quyền của hãng (đã `.gitignore`).

---

## Tính năng chính

1. **Việt hóa giao diện đầy đủ + Font tiếng Việt + Đọc sách E-book tiếng Việt**
   - Bổ sung bộ font tiếng Việt đầy đủ dấu cho phân vùng `/EXNOR:A` (`build_flash_vi.py`) — giúp hiển thị **sách E-book tiếng Việt (`.txt` UTF-8 có dấu)**, tên bài hát tiếng Việt và toàn bộ giao diện không còn lỗi ô vuông/mất dấu.
   - Việt hóa toàn bộ chuỗi giao diện hệ thống trong slot ngôn ngữ `zht` (`common.zht`, `launcher.zht`, `music.zht`, `ebook.zht`, `tools.zht`, `bt_app.zht`, `radio.zht`, `record.zht`, `study.zht`, `popup.zht`...).
2. **Giao diện màn hình chính mới (sắc nét, ổn định 100% RAM gốc)**
   - Thiết kế lại nền thẻ ứng dụng `PIC1` (`240×360`, 1-bit độ tương phản cao, nén `liblz4-HC` mức 12 vừa khít slot gốc `≤ 2,537 B`, giữ nguyên kích thước `launcher.res = 10,708 B` và RAM `pool 0` chuẩn gốc).
   - Bố cục gọn gàng: 2 thẻ nổi bật (**Nghe nhạc**, **Từ điển**) + **Đồng hồ** + lưới 8 ứng dụng (**Công cụ**, **Đọc sách**, **Tệp tin**, **Bluetooth**, **Ghi âm**, **Báo thức**, **Đài FM**, **Cài đặt**).

![Xem trước màn hình chính tiếng Việt Famue BF01](docs/home_preview.png)

3. **Debloat (tinh gọn hệ thống)**
   - Xóa **284 file ngôn ngữ dư thừa** trong `SDFS_K` (`385 → 101` file, giảm dung lượng từ `819 KB → 348 KB`).
   - Rút gọn menu **Cài đặt → Ngôn ngữ** trong `APP` chỉ còn 3 lựa chọn gọn nhẹ: **English**, **Tiếng Việt**, **简体中文**.
   - Nới ngưỡng kiểm tra dung lượng trống khi cập nhật thư viện (`9MB → 0MB`) để máy quét nhạc/sách bình thường ngay cả khi thẻ nhớ gần đầy.
   - Giữ **100% mã nguồn ứng dụng gốc** (không chèn app custom, không ghi đè vùng mã) → chạy mượt, ổn định lâu dài.

---

## Hướng dẫn cài đặt & nạp firmware (Linux)

### 1. Chuẩn bị môi trường

Cài các gói hệ thống cần thiết (Ubuntu/Debian):
```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pil libusb-1.0-0 liblz4-1
```

Tạo virtual environment `~/adfu-venv` và cài công cụ giao tiếp Actions ADFU:
```bash
python3 -m venv ~/adfu-venv
~/adfu-venv/bin/pip install pyusb pillow actions-adfu
```

Clone repository này:
```bash
git clone https://github.com/tessal-hub/famue_firmware_vietnamese.git
cd famue_firmware_vietnamese
```

> Cần file loader `extracted/adfus_u.bin` trích xuất từ gói firmware gốc của Famue BF01 (file `.fw` dạng `ACTTEST0`) để nạp qua ADFU.

---

### 2. Sao lưu & dump firmware gốc từ máy (BẮT BUỘC)

1. Bật máy **Famue BF01** và cắm cáp USB (cáp truyền dữ liệu tốt) vào máy tính.
2. Kiểm tra máy đã nhận USB chưa:
   ```bash
   lsusb | grep 10d6
   ```
   - `10d6:b00b`: máy đang ở chế độ USB lưu trữ (MSC).
   - `10d6:10d6`: máy đã ở chế độ nạp ADFU.
3. Chuyển máy từ MSC sang ADFU (nếu đang là `10d6:b00b`):
   ```bash
   sudo ~/adfu-venv/bin/python -m actions_adfu.cli switch --wait 15
   lsusb | grep 10d6   # phải hiện 10d6:10d6
   ```
4. Dump và sao lưu toàn bộ flash (tạo `bf01_stock_4mb.bin.bak`, `bf01_ext_nor_4mb.bin.bak`, `bf01_app_plain.bin`, `bf01_sdfs_k_plain.bin`):
   ```bash
   sudo ~/adfu-venv/bin/python dump_bf01_flash.py
   cp bf01_stock_4mb.bin bf01_stock_4mb.bin.bak
   chmod 444 bf01_stock_4mb.bin.bak
   ```

---

### 3. Nạp font tiếng Việt & bản dịch cơ sở (`/EXNOR:A` + `SDFS_K`)

Bước này thêm đầy đủ dấu tiếng Việt vào bộ font trên chip Ext NOR và tạo bản dịch cơ sở:
```bash
sudo ~/adfu-venv/bin/python build_flash_vi.py
```

---

### 4. Dựng firmware Việt hóa + Giao diện mới + Debloat

Tạo 2 file ảnh sạch (`bf01_app_v2.bin` và `bf01_sdfs_k_v2.bin`) và kiểm tra offline trước khi nạp:
```bash
python3 custom_fw/build_app_v2.py
python3 custom_fw/build_home_sdfs.py
~/adfu-venv/bin/python custom_fw/flash_v2.py --dry-check
```
Kết quả phải báo **`Dry check OK.`** mới tiến hành nạp.

---

### 5. Nạp vào Famue BF01

Cắm máy (để ở chế độ bình thường `10d6:b00b` hoặc ADFU `10d6:10d6` đều được, script sẽ tự chuyển sang ADFU) và chạy:
```bash
sudo ~/adfu-venv/bin/python custom_fw/flash_v2.py
```

Quá trình nạp sẽ tự động thực hiện:
1. Chuyển máy sang ADFU (`10d6:10d6`) và tải `adfus_u.bin`.
2. Ghi `APP v2` (`0x014000`, 412 sector) và xác minh **100% SHA256 qua XIP**.
3. Ghi `SDFS_K v2` (`0x337000`, 85 sector) và xác minh **100% SHA256 qua XIP**.
4. Tự động khởi động lại máy (`af sub=1`).

Sau khi máy khởi động lại: vào **Settings → Language → Tiếng Việt** (máy có thể đã chọn sẵn Tiếng Việt).

#### Các tùy chọn nạp nhanh / khôi phục
- **Chỉ nạp lại giao diện & ngôn ngữ (`SDFS_K`)**:
  ```bash
  sudo ~/adfu-venv/bin/python custom_fw/flash_v2.py --sdfs-only
  ```
- **Chỉ nạp lại `APP`**:
  ```bash
  sudo ~/adfu-venv/bin/python custom_fw/flash_v2.py --app-only
  ```
- **Khôi phục `APP` gốc 100% của hãng**:
  ```bash
  sudo ~/adfu-venv/bin/python custom_fw/flash_v2.py --app-only --app-file bf01_app_plain.bin
  ```

#### Xử lý khi USB không phản hồi / không thấy `10d6:10d6`
- Script `flash_v2.py` hỗ trợ tự động chuyển `10d6:b00b → 10d6:10d6` và tự thử lại trong **1 lần chạy duy nhất**.
- Nếu máy bị treo USB hoặc không thấy `10d6:10d6`: rút cáp USB, **giữ nút Nguồn ~8 giây** để tắt hẳn máy, sau đó cắm lại cáp USB (hoặc bật nguồn lại) rồi chạy lại lệnh nạp.

---

## Cấu trúc các script chính

| File | Vai trò |
|---|---|
| `custom_fw/build_app_v2.py` | Dựng `bf01_app_v2.bin` (100% ổn định gốc + debloat menu 3 ngôn ngữ + nới ngưỡng quét thư viện) |
| `custom_fw/build_home_sdfs.py` | Dựng `bf01_sdfs_k_v2.bin` (giao diện Home 1-bit `liblz4-HC` mới + chuỗi Việt hóa + debloat 284 file ngôn ngữ) |
| `custom_fw/flash_v2.py` | Công cụ nạp an toàn (chặn ghi `< 0x014000`), ghi PIO mã hóa 32B, xác minh SHA256 qua XIP slot 7 và tự reboot |
| `build_flash_vi.py` | Từ điển dịch `VI_MAP`, dựng font tiếng Việt `/EXNOR:A` và gói ngôn ngữ cơ sở |
| `dump_bf01_flash.py` | Đọc thông tin chip và dump flash qua ADFU |
| `strings_eng.json` | Danh sách chuỗi UI tiếng Anh gốc trích xuất từ Famue BF01 |

---

## Ghi chú kỹ thuật (Reverse Engineering)

- **Bản đồ phân vùng SPI NOR nội (4MB, PUYA P25D32SH)**:
  - `0x000000..0x014000`: `mbrec` / `param` / `recovery` (**tuyệt đối không ghi đè**)
  - `0x014000` (`0x19C000` B): `fw0_sys` (`APP`, map XIP tại `0x10000000`)
  - `0x1B0000` (`0x182000` B): `fw0_sdfs`
  - `0x337000` (`0x0C8000` B): `fw0_sdfs` id=20 (`/NOR:K/` — tài nguyên UI & ngôn ngữ)
- **Ghi flash mã hóa**: Dùng `adfus_u.bin` với ghi PIO từng chunk 32 byte + xác minh giải mã phần cứng qua cửa sổ XIP slot 7 (`0x10200000`), luôn khôi phục thanh ghi cache/CMU/RMU sau khi đọc.
- **Định dạng `launcher.res`**: Ảnh `PIC1` dùng giải nén `LZ4_decompress_safe` chuẩn (`MFLIMIT=12`, `LASTLITERALS=5`) và bắt buộc giữ kích thước `launcher.res` cố định `10,708 B` để tương thích 100% với bộ giải mã firmware gốc.

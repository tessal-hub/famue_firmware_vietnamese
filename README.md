# Famue D53 (Actions ATS30xx) – Các bước dump & phân tích firmware

Công cụ: `~/adfu-venv` (package `actions_adfu`), `arm-none-eabi-objdump`, Python 3, `sudo` cho USB.

## 1. Chuẩn bị
- Thiết bị vào chế độ ADFU: USB `10d6:10d6` (ROM). `lsusb | grep 10d6`.
- Gói `d53.fw` (container ACTTEST0). Đọc bằng `actions_adfu.firmware.Firmware("d53.fw")`; file dữ liệu XOR 0x38, `.pyd/.pyo` là module mã hóa (bỏ qua).
- Giải nén `adfus_u.bin` (loader chạy ở 0x01010000), `mbrec.bin`, `app.bin`, `sdfs*.bin`, `firmware.xml`, `product.ini`.

## 2. Nạp loader và giao tiếp
- `RomSession`: `write_ram`, `run` để nạp `adfus_u.bin` (0x2FF70000, entry 0x2FF70001).
- `LoaderSession` lệnh 2 ký tự: `rs` (đọc flash raw), `ws` (ghi raw), `es` (xóa), `rm`/`wm` (đọc/ghi bộ nhớ/thanh ghi), `is` (chọn storage: sub=0 spinor0, sub=3 ext_nor), `af` (reboot).

## 3. Phát hiện flash bị mã hóa
- `rs` trả dữ liệu ngẫu nhiên (đã scramble) ở 0x1000, 0x14000, 0x1b0000...
- Đọc qua XIP (0x10000000) khi bật giải mã phần cứng cho ra plaintext.

## 4. Bật XIP giải mã phần cứng (qua `rm`/`wm`)
```
CMU 0x40001004 |= 1<<8 ;  RMU 0x40000000 |= 1<<8     # clock + reset SPI0_CACHE
0x40014000 = 0x21 ; 0x40014004 = 1                    # bật cache + invalidate
0x40028000 = (orig | 0x20301000) & ~0x100             # XIP + giải mã
```
Đọc trực tiếp: mbrec @0x10000000, param @0x10001000, app @0x10014000.
Vùng > 1 MB: dùng cửa sổ map slot 7:
```
0x40010338 = 0x10200000 ; 0x4001033c = <nor_offset> ; 0x40014004 = 1
```
rồi đọc 0x10200000. **Luôn khôi phục thanh ghi cũ sau khi xong** (khối `finally`).

## 5. Dump plaintext
- `bf01_mbrec_plain.bin`, `bf01_param_plain.bin` (bảng ACPT, 16 partition × 24 B).
- `bf01_app_plain.bin` (0x14000, 0x19c000 – đọc 2 nửa: 0x100000 + 0x9c000).
- `bf01_sdfs_plain.bin` (0x1b0000, 0x182000), `bf01_sdfs_k_plain.bin` (0x337000, 0xc8000).
- Giải SDFS bằng `firmware.sdfs_entries()` → thư mục `unpacked_sdfs_k/` (385 file: `*.res/.sty/.<lang>` UI, chuỗi dạng `RES\x19`).

## 6. Ext NOR (/EXNOR:A, 4 MB)
```
is sub=3 ; rs từng 4096 B từ 0 → 0x400000 ; is sub=0
```
Lưu `bf01_ext_nor_4mb.bin` (+ bản `.bak` chỉ đọc), giải vào `unpacked_ext_nor/`: `sans12/14/16/18/20.font` (LVGL bitmap font) và `sdfs.txt`. **Giữ backup trước mọi thao tác ghi.**

## 7. Phân tích mã
`arm-none-eabi-objdump -D -b binary -m arm -M force-thumb --adjust-vma=<base> file.bin`
Base: adfus_u 0x01010000, app 0x10000000 (app_d53 0x10014000 cho bản mã hóa). Tìm literal thanh ghi (0x40010xxx, 0x40014xxx, 0x40028xxx) và chuỗi để xác định hàm (`spimem_transfer` @0x100563a4, `ota_storage_*`, mapping NOR:K).

## 8. Kết quả kiểm tra ghi
- `ws` ghi plaintext raw; đọc XIP ra dữ liệu bị scramble → `ws` không áp dụng biến đổi phía ghi.
- Thử self-inverse và `ws sub=1/2/4`: không đổi kết quả.
- Vùng thử 0x250000 đã được xóa về 0xFF.
- Việc cần làm: tìm biến đổi ghi (seed/randomizer ở 0x40028030, cờ trong `spimem_transfer`).

## 9. Font tiếng Việt
Kiểm tra glyph (parse cmap LVGL): sans12/14 chỉ có ~95 ký tự Latin; sans16/18/20 thiếu 45/74 ký tự VN (ả, ạ, ấ, ầ, ẩ, ẫ, ậ, ắ...). Cần tạo font mới có glyph VN, đóng vào SDFS ext_nor, ghi lại và (nếu ext_nor không mã hóa) kiểm tra bằng XIP/`rs`.

## Lưu ý an toàn
Không ghi vào vùng 0x0–0x14000 (boot/param/recovery) khi chưa có backup và cách phục hồi qua ADFU.

## Cách vào ADFU khi cắm USB
Máy chạy firmware bình thường sẽ hiện `10d6:b00b` (mass storage). Chuyển sang ADFU `10d6:10d6` bằng lệnh SCSI vendor 0xCB (sau khi nhận dạng 0xCC = `ACTIONSUSBD`):
```bash
sudo ~/adfu-venv/bin/python -m actions_adfu.cli switch --wait 15
# hoặc: sudo ~/actions_flash/actions_dump --id 10d6:b00b adfu_reboot
lsusb | grep 10d6    # phải thấy 10d6:10d6
```
Mỗi lần loader chạy `run`/`af` máy reboot ra khỏi ADFU, cần switch lại.

## Các script
| File | Mục đích |
|---|---|
| `dump_bf01_flash.py` | Đọc flash ID/chip info, dump qua loader |
| `build_flash_vi.py` | Dựng sdfs_k/ext_nor tiếng Việt (VI_MAP) và ghi flash |
| `fix_home_sdfs_k.py`, `rescue_home_and_probe.py` | Sửa/khôi phục màn hình home |
| `strings_eng.json` | Chuỗi UI tiếng Anh trích xuất |

## Pháp lý / an toàn
Dự án nghiên cứu reverse engineering phục vụ tương tác/bản địa hóa trên thiết bị của chính mình. Repo **không** chứa firmware, dump flash hay font của hãng (đã `.gitignore`); hãy tự dump từ máy của bạn. Ghi flash có thể làm brick máy: luôn giữ backup (`*.bak`) trước khi ghi. Không có bảo hành.

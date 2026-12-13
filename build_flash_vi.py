import hashlib, os, struct, time, usb.core
from actions_adfu import protocol as P, cli, firmware as F

VI_MAP = {
    "bt_app.eng": {
        "STR1": "Thiết bị khả dụng", "STR2": "Đã ghép đôi",
    },
    "ebook.eng": {
        "STR1": "Đánh dấu", "STR2": "0/0", "STR3": "Trang:",
    },
    "launcher.eng": {
        "STR1": "Báo thức", "STR2": "Bluetooth", "STR3": "Thư mục", "STR4": "Đọc sách",
        "STR5": "Trò chơi", "STR6": "Hình ảnh", "STR7": "Đài FM", "STR8": "Ghi âm",
        "STR9": "Cài đặt", "STR10": "Anki Mini", "STR11": "Hệ thống", "STR12": "Công cụ",
        "STR13": "Nghe nhạc",
    },
    "music.eng": {
        **{f"STR{i}": f"Yêu thích {i}" for i in range(1, 11)},
        "STR11": "Album", "STR12": "Tất cả bài hát", "STR13": "Xác nhận", "STR14": "Bộ chỉnh âm",
        "STR15": "Yêu thích 1", "STR16": "Yêu thích 10",
        **{f"STR{15+i}": f"Yêu thích {i}" for i in range(2, 10)},
        "STR25": "Nghệ sĩ", "STR26": "Thể loại",
    },
    "picture.eng": {
        "STR1": "Hình nền", "STR2": "Màn hình chờ",
    },
    "popup.eng": {
        "STR1": "Có", "STR2": "Nghỉ ngắn", "STR3": "Đang cập nhật...", "STR4": "Cập nhật xong",
        "STR5": "Hủy", "STR6": "Tắt nguồn", "STR7": "Khởi động lại", "STR8": "Chỉ sạc",
        "STR9": "Chọn chế độ kết nối USB!", "STR10": "Truyền dữ liệu",
    },
    "radio.eng": {"STR1": "Bản ghi FM"},
    "record.eng": {"STR1": "NULL", "STR2": "Bản ghi âm"},
    "setting.eng": {"STR1": "NULL", "STR2": "NULL", "STR3": "NULL", "STR4": "NULL"},
    "study.eng": {
        "STR1": "Từ điển Trung-Anh", "STR2": "Từ điển Hán ngữ", "STR3": "Từ điển thành ngữ",
        "STR4": "Cổ Hán ngữ", "STR5": "Từ điển phổ thông", "STR6": "Từ điển chữ Hán",
        "STR7": "Xuất xứ", "STR8": "Từ loại", "STR9": "Từ vựng", "STR10": "Đa âm tiết",
        "STR11": "Đa âm", "STR12": "Giải nghĩa", "STR13": "Đồng nghĩa", "STR14": "Cách dùng",
        "STR15": "Đặt câu", "STR16": "Từ điển", "STR17": "Từ điển Anh",
        "STR18": "Thêm vào sổ từ", "STR19": "Trái nghĩa", "STR20": "Từ phái sinh",
        "STR21": "Học từ mới", "STR22": "Câu ví dụ", "STR23": "Dạng từ", "STR24": "Phiên âm",
        "STR25": "Anh | ", "STR26": "Mỹ | ", "STR27": "Cụm từ", "STR28": "Đồng nghĩa",
        "STR29": "Từ", "STR30": "Sổ từ mới",
    },
    "tools.eng": {
        "STR1": "NULL", "STR2": "Nhạc báo thức", "STR3": "Nhập nội dung", "STR4": "Nhập tiêu đề",
    },
    "udisk.eng": {
        "STR1": "Đã kết nối", "STR2": "Đang tải xuống", "STR3": "Đang truyền dữ liệu...", "STR4": "Đang tải lên",
    },
    "upgrade.eng": {"STR1": "Đang nâng cấp..."},
    "common.eng": {
        "STR1": "Thêm đánh dấu", "STR2": "Thêm vào danh sách", "STR3": "Báo thức", "STR4": "Chu kỳ báo thức",
        "STR5": "Hàng ngày", "STR6": "Một lần", "STR7": "Hàng tuần", "STR8": "Ngày làm việc",
        "STR9": "Nhạc báo thức", "STR10": "Tắt báo thức", "STR11": "Bật báo thức", "STR12": "Bật/Tắt báo thức",
        "STR13": "Giờ báo thức", "STR14": "Âm lượng báo thức", "STR15": "Album", "STR16": "Tất cả bài hát",
        "STR17": "Dò tự động", "STR18": "Dò kênh tự động?", "STR19": "Tự động phát", "STR20": "Thời gian đèn nền",
        "STR21": "Băng tần thường", "STR22": "Băng tần Châu Âu", "STR23": "Băng tần Nhật", "STR24": "Băng tần FM",
        "STR25": "Cỡ chữ lớn", "STR26": "Bluetooth", "STR27": "Đánh dấu", "STR28": "Phát tiếp",
        "STR29": "Độ sáng", "STR30": "Thư mục", "STR31": "Bluetooth đang tắt", "STR32": "Ghép đôi",
        "STR33": "Đã kết nối", "STR34": "Kết nối thất bại", "STR35": "Hãy ngắt kết nối trước", "STR36": "Bật/Tắt Bluetooth",
        "STR37": "Đã ghép đôi", "STR38": "Hủy ghép đôi", "STR39": "Hủy ghép đôi?", "STR40": "Truyền file Bluetooth",
        "STR41": "Đang kết nối...", "STR42": "Danh sách thiết bị", "STR43": "Tắt Bluetooth", "STR44": "Bật Bluetooth",
        "STR45": "Lỗi khởi tạo Bluetooth", "STR46": "Mở chia sẻ file", "STR47": "Đã bật Bluetooth", "STR48": "Kết nối",
        "STR49": "Hãy bật Bluetooth", "STR50": "Tìm thiết bị", "STR51": "Tìm kiếm xong!", "STR52": "Đang tìm...",
        "STR53": "Không", "STR54": "Hủy", "STR55": "Xác nhận", "STR56": "Có",
        "STR57": "Máy tính", "STR58": "Lịch", "STR59": "Thẻ nhớ", "STR60": "Lỗi thẻ nhớ",
        "STR61": "Đã tháo thẻ nhớ", "STR62": "Hãy kết nối thiết bị", "STR63": "Đang kết nối...", "STR64": "Cập nhật danh sách",
        "STR65": "Cài đặt ngày", "STR66": "Ngày và giờ", "STR67": "Ngày Tháng Năm", "STR68": "Định dạng ngày",
        "STR69": "Tháng Ngày Năm", "STR70": "Năm Tháng Ngày", "STR71": "Lỗi giải mã!", "STR72": "Đặt hình nền mặc định",
        "STR73": "Đặt màn chờ mặc định", "STR74": "Hình nền mặc định", "STR75": "Xóa đánh dấu", "STR76": "Xóa khỏi danh sách",
        "STR77": "Xóa tất cả kênh mẫu", "STR78": "Xóa", "STR79": "Xóa tất cả", "STR80": "Xóa tất cả tệp?",
        "STR81": "Mọi dữ liệu sẽ bị xóa, tiếp tục?", "STR82": "Không thể xóa!", "STR83": "Xóa %s", "STR84": "Đã xóa xong!",
        "STR85": "Xóa kênh mẫu", "STR86": "Xóa hết kênh mẫu?", "STR87": "Xóa kênh %s?", "STR88": "Thêm thất bại!",
        "STR89": "Đã thêm thành công!", "STR90": "Từ này đã tồn tại!", "STR91": "Không có file từ điển!", "STR92": "Không thấy từ vựng!",
        "STR93": "Không tìm thấy từ!", "STR94": "Lỗi bộ nhớ!", "STR95": "Bộ nhớ đã đầy!", "STR96": "Không đủ dung lượng!",
        "STR97": "Còn trống: %s MB\nTổng: %s MB", "STR98": "Dung lượng", "STR99": "Cài đặt hiển thị", "STR100": "Đọc sách",
        "STR101": "Bộ chỉnh âm", "STR102": "Cổ điển", "STR103": "Tùy chỉnh", "STR104": "Điện tử",
        "STR105": "Funk", "STR106": "Hip-hop", "STR107": "Jazz", "STR108": "Tắt",
        "STR109": "Rock", "STR110": "Khôi phục gốc", "STR111": "Lỗi", "STR112": "Yêu thích",
        "STR113": "Yêu thích 1", "STR114": "Yêu thích 10", "STR115": "Yêu thích 2", "STR116": "Yêu thích 3",
        "STR117": "Yêu thích 4", "STR118": "Yêu thích 5", "STR119": "Yêu thích 6", "STR120": "Yêu thích 7",
        "STR121": "Yêu thích 8", "STR122": "Yêu thích 9", "STR123": "Đã mở chia sẻ file", "STR124": "Đang kiểm tra tên tệp...",
        "STR125": "Không có tệp", "STR126": "Không hỗ trợ định dạng!", "STR127": "Mở tệp thất bại!", "STR128": "Đã lưu tệp",
        "STR129": "Gửi tệp hoàn tất!", "STR130": "Gửi tệp thất bại!", "STR131": "Đang truyền tệp, vui lòng chờ!", "STR132": "Tệp quá lớn!",
        "STR133": "Lỗi phần cứng!", "STR134": "Chất lượng ghi FM", "STR135": "Chọn cỡ chữ", "STR136": "Định dạng thiết bị",
        "STR137": "Định dạng thất bại!", "STR138": "Thông tin", "STR139": "Ngôn ngữ",
        "STR144": "English", "STR160": "简体中文", "STR165": "Tiếng Việt",
        "STR167": "10 giây", "STR168": "20 giây", "STR169": "30 giây", "STR170": "Luôn bật",
        "STR171": "Giãn dòng", "STR172": "Bộ nhớ trong", "STR173": "Dò thủ công", "STR174": "Thông tin Bluetooth",
        "STR175": "Sổ tay", "STR176": "Đếm bước chân", "STR177": "Xóa lịch sử", "STR178": "Lịch sử",
        **{f"STR{178+i}": f"Lịch sử {i}" for i in range(1, 10)},
        "STR188": "Thông tin cá nhân", "STR189": "Chiều cao", "STR190": "Độ dài bước", "STR191": "Cân nặng",
        "STR192": "Lệch tần số: 0x%s", "STR193": "Sai mật khẩu!", "STR194": "Lưu số bước?", "STR195": "Kênh đã tồn tại!",
        "STR196": "Danh sách kênh đầy!", "STR197": "Xóa bản ghi?", "STR198": "Không có lịch sử!", "STR199": "Sổ từ đã đầy!",
        "STR200": "Nghe nhạc", "STR201": "Vui lòng lắp thẻ nhớ!", "STR202": "Không tìm thấy đài!", "STR203": "Tắt", "STR204": "Bật",
        "STR205": "Chọn trang", "STR206": "Hình ảnh", "STR207": "Chế độ phát", "STR208": "Tốc độ phát",
        "STR209": "Thông tin máy", "STR210": "Phiên bản: %s\nNgày: %s", "STR211": "Đang phát", "STR212": "Danh sách phát",
        "STR213": "Cập nhật thất bại!", "STR214": "Cập nhật xong", "STR215": "Hãy lưu tệp trước!", "STR216": "Tắt nguồn tiết kiệm pin",
        "STR217": "Đài FM", "STR218": "Cắm tai nghe làm ăng-ten FM",
        "STR228": "Chất lượng ghi âm", "STR229": "Tệp ghi âm", "STR230": "Định dạng ghi âm",
        "STR233": "Nguồn ghi âm", "STR234": "Line-in", "STR235": "Micrô", "STR236": "Chế độ lọc giọng",
        "STR237": "Tắt lọc giọng", "STR238": "Bật lọc giọng", "STR239": "Tệp ghi FM", "STR240": "Đang kết nối, vui lòng chờ...",
        "STR241": "Ghi âm", "STR242": "Số lần lặp", "STR243": "Khoảng lặp", "STR244": "Chế độ lặp",
        "STR245": "Khôi phục cài đặt gốc?", "STR246": "Nhạc trên thẻ nhớ", "STR247": "Nhạc chuông có sẵn", "STR248": "Lưu kênh mẫu",
        "STR249": "Kênh đã lưu", "STR250": "Lưu %s vào kênh mẫu?", "STR251": "Đồng hồ số", "STR252": "Đồng hồ kim",
        "STR253": "Màn hình chờ", "STR254": "Cài đặt", "STR255": "Cài đặt ngày", "STR256": "Bật/Tắt loa ngoài",
        "STR257": "Đã cài đặt xong", "STR258": "Cài đặt giờ", "STR259": "Giới hạn âm lượng", "STR260": "Hẹn giờ tắt",
        "STR261": "Cài đặt tắt nguồn", "STR262": "Nghệ sĩ", "STR263": "Cỡ chữ nhỏ", "STR264": "Gửi tệp",
        "STR265": "Gửi thư mục", "STR266": "Kết nối thành công %s", "STR267": "Phát nhạc nền", "STR268": "Bắt đầu ghi FM",
        "STR269": "Bấm giờ", "STR270": "Thể loại", "STR271": "Thành công!", "STR272": "Nâng cấp hệ thống",
        "STR273": "Định dạng 12 giờ", "STR274": "Định dạng 24 giờ", "STR275": "Cài đặt giờ", "STR276": "Định dạng giờ",
        "STR277": "Đến đánh dấu", "STR278": "Công cụ", "STR279": "Cập nhật danh sách", "STR280": "Video",
        "STR281": "Giới hạn âm lượng", "STR282": "Cài đặt âm thanh", "STR283": "Đang chờ...", "STR284": "Cập nhật danh sách phát?",
        "STR285": "Lưu %s?", "STR286": "Trống",
    },
}

def rebuild_res19(orig_bytes, overrides):
    assert orig_bytes[:4] == b"RES\x19"
    cnt = struct.unpack_from("<H", orig_bytes, 4)[0]
    hdr_tail = orig_bytes[6:16]
    entries = []
    for i in range(cnt):
        off, ln, typ = struct.unpack_from("<IHB", orig_bytes, 16 + i*16)
        sid_raw = orig_bytes[16 + i*16 + 7 : 16 + (i+1)*16]
        sid = sid_raw.split(b"\0")[0].decode("latin1")
        txt = orig_bytes[off : off + ln].rstrip(b"\0").decode("utf-8", "replace")
        if sid in overrides:
            txt = overrides[sid]
        entries.append((typ, sid_raw, txt.encode("utf-8") + b"\0"))
    base = 16 + cnt * 16
    dir_buf, str_buf = bytearray(), bytearray()
    for typ, sid_raw, raw in entries:
        dir_buf += struct.pack("<IHB", base + len(str_buf), len(raw), typ) + sid_raw
        str_buf += raw
    return b"RES\x19" + struct.pack("<H", cnt) + hdr_tail + bytes(dir_buf) + bytes(str_buf)

def sdfs_pack(files):
    n = len(files)
    first = (n + 2) * 32
    cursor = first
    entries, data = [], bytearray()
    for name, blob in files:
        pad = cursor - (first + len(data))
        data += bytes(pad) + blob
        entries.append((name, cursor, len(blob), blob))
        cursor = (cursor + len(blob) + 31) & ~31
    data += bytes(cursor - (first + len(data)))
    dirb = b"".join(
        name.encode().ljust(12, b"\0") + struct.pack("<II", off, size) + bytes(8) + struct.pack("<I", F.sum32_full_words(blob))
        for name, off, size, blob in entries
    )
    head = b"sdfs.bin".ljust(12, b"\0") + struct.pack("<II", n, cursor) + bytes(4) + struct.pack("<II", F.sum32(dirb), F.sum32(bytes(data)))
    return head + dirb + bytes(32) + bytes(data)

# 1. Build sdfs_k_custom: giu tat ca file khong phai ngon ngu + chi giu .eng, .zhc, .zht (Tieng Viet)
DROP_EXTS = {'ar','cz','da','du','fi','fr','ge','gr','he','hu','in','it','jp','ko','no','pol','por','ro','ru','sl','sp','sw','th','tu'}
orig_img = open("bf01_sdfs_k_plain.bin", "rb").read()
out_files = []
for fn, off, sz in F.sdfs_entries(orig_img):
    ext = fn.rsplit(".", 1)[1] if "." in fn else ""
    if ext in DROP_EXTS:
        continue
    blob = orig_img[off:off+sz]
    if ext == "zht":
        eng_fn = fn[:-3] + "eng"
        eng_blob = open(f"unpacked_sdfs_k/{eng_fn}", "rb").read()
        blob = rebuild_res19(eng_blob, VI_MAP.get(eng_fn, {}))
    elif fn in ("common.eng", "common.zhc"):
        blob = rebuild_res19(blob, {"STR165": "Tiếng Việt"})
    out_files.append((fn, blob))

sdfs_raw = sdfs_pack(out_files)
assert len(sdfs_raw) <= 0x0c8000, f"sdfs_k qua lon: {len(sdfs_raw)}"
padded_len = (len(sdfs_raw) + 0xFFF) & ~0xFFF
img = sdfs_raw + b"\xff" * (padded_len - len(sdfs_raw))
open("bf01_sdfs_k_custom.bin", "wb").write(img)
want_sha = hashlib.sha256(img).hexdigest()
print(f"Built bf01_sdfs_k_custom.bin: {len(out_files)} files (was 385), {len(sdfs_raw):,} B (padded {padded_len:,} B / 819,200 B)")

# 2. Flash encrypted vao 0x337000 theo sector 4 KB + verify 100% qua XIP
dev = usb.core.find(idVendor=0x10d6, idProduct=0x10d6)
assert dev is not None, "Khong thay 10d6:10d6!"
loader = P.LoaderSession(cli.UsbLink(dev))
rd32 = lambda a: struct.unpack("<I", loader.read_cmd(P.command("rm", length=4, address=a), 4))[0]
wr32 = lambda a, v: loader.cmd_raw(P.command("wm", length=4, address=a), struct.pack("<I", v))

BASE_NOR = 0x337000
PATCH_ADDR = 0x010155ac
orig_w = loader.read_cmd(P.command("rm", length=4, address=PATCH_ADDR), 4)
assert orig_w[2:4] == b"\x06\xd0", f"Unexpected opcode at 0x010155ae: {orig_w.hex()}"
orig_rmu, orig_cmu = rd32(0x40000000), rd32(0x40001004)
orig_ctl, orig_cache = rd32(0x40028000), rd32(0x40014000)

try:
    loader.cmd_raw(P.command("wm", length=4, address=PATCH_ADDR), orig_w[:2] + b"\x00\xbf")
    print(f"Erasing & writing {padded_len // 0x1000} sectors (4 KB) at 0x{BASE_NOR:06x}...")
    for off in range(0, padded_len, 0x1000):
        loader.cmd_raw(P.command("es", length=0x1000, address=BASE_NOR + off), timeout_ms=30000)
        loader.cmd_raw(P.command("ws", length=0x1000, address=BASE_NOR + off), img[off:off+0x1000])
finally:
    loader.cmd_raw(P.command("wm", length=4, address=PATCH_ADDR), orig_w)

print("Verifying full XIP readback...")
try:
    wr32(0x40001004, orig_cmu | (1 << 8))
    wr32(0x40000000, orig_rmu | (1 << 8))
    time.sleep(0.005)
    wr32(0x40014000, 0x21)
    wr32(0x40014004, 1)
    time.sleep(0.005)
    wr32(0x40028000, (orig_ctl | 0x20301000) & ~0x100)
    wr32(0x40010338, 0x10200000)
    wr32(0x4001033c, BASE_NOR)
    wr32(0x40014004, 1)
    time.sleep(0.005)
    rb = bytearray()
    for off in range(0, padded_len, 0x1000):
        rb += loader.read_cmd(P.command("rm", length=0x1000, address=0x10200000 + off), 0x1000)
finally:
    wr32(0x40010338, 0)
    wr32(0x4001033c, 0)
    wr32(0x40028000, orig_ctl)
    wr32(0x40014000, orig_cache)
    wr32(0x40000000, orig_rmu)
    wr32(0x40001004, orig_cmu)

got_sha = hashlib.sha256(rb).hexdigest()
assert got_sha == want_sha, f"XIP VERIFY FAILED! want={want_sha} got={got_sha}"
print(f"SUCCESS! sdfs_k_custom verified 100% via XIP (SHA256={got_sha[:16]}...)")

import hashlib, os, struct, time, usb.core
from actions_adfu import protocol as P, cli, firmware as F

# Load VI_MAP, rebuild_res19, sdfs_pack tu build_flash_vi.py
src = open("build_flash_vi.py", encoding="utf-8").read().split("# 1. Build sdfs_k_custom")[0]
ns = {"struct": struct, "F": F}
exec(src, ns)
VI_MAP, rebuild_res19, sdfs_pack = ns["VI_MAP"], ns["rebuild_res19"], ns["sdfs_pack"]

# --- 1. Pure-Python LZ4 block decode & encode (100% spec-compliant) ---
def lz4_dec(src):
    out = bytearray(); i = 0; n = len(src)
    while i < n:
        tok = src[i]; i += 1
        lit = tok >> 4
        if lit == 15:
            while i < n:
                b = src[i]; i += 1; lit += b
                if b != 255: break
        out.extend(src[i:i+lit]); i += lit
        if i >= n: break
        off = src[i] | (src[i+1] << 8); i += 2
        mlen = (tok & 0x0f) + 4
        if (tok & 0x0f) == 15:
            while i < n:
                b = src[i]; i += 1; mlen += b
                if b != 255: break
        st = len(out) - off
        for k in range(mlen): out.append(out[st + k])
    return bytes(out)

def lz4_enc(src):
    n = len(src); out = bytearray(); ht = {}
    anchor = 0; i = 0; mflimit = n - 12; matchlimit = n - 5
    while i < mflimit:
        key = src[i:i+4]
        ref = ht.get(key, -1)
        ht[key] = i
        if ref >= 0 and (i - ref) <= 0xFFFF and src[ref:ref+4] == key:
            ml = 4
            while i + ml < matchlimit and src[ref + ml] == src[i + ml]:
                ml += 1
            lit = i - anchor
            tok = (min(lit, 15) << 4) | min(ml - 4, 15)
            out.append(tok)
            if lit >= 15:
                rem = lit - 15
                while rem >= 255: out.append(255); rem -= 255
                out.append(rem)
            out.extend(src[anchor:i])
            off = i - ref
            out.append(off & 0xFF); out.append(off >> 8)
            if ml - 4 >= 15:
                rem = ml - 19
                while rem >= 255: out.append(255); rem -= 255
                out.append(rem)
            i += ml; anchor = i
        else:
            i += 1
    lit = n - anchor
    out.append(min(lit, 15) << 4)
    if lit >= 15:
        rem = lit - 15
        while rem >= 255: out.append(255); rem -= 255
        out.append(rem)
    out.extend(src[anchor:])
    return bytes(out)

# --- 2. Tao anh nen Home moi 240x360 (8 icon gon gang) & cap nhat launcher.res ---
res = bytearray(open("unpacked_sdfs_k/launcher.res", "rb").read())
old_raw = lz4_dec(bytes(res[0x3c0+4 : 0x3c0+2537]))
W, H = 240, 360
new_raw = bytearray(b"\xff" * (W * H * 2))  # nen trang tinh 0xFFFF

def blit_crop(sx, sy, sw, sh, dx, dy):
    for row in range(sh):
        s_off = ((sy + row) * W + sx) * 2
        d_off = ((dy + row) * W + dx) * 2
        new_raw[d_off:d_off + sw * 2] = old_raw[s_off:s_off + sw * 2]

def set_px(x, y, black=True):
    if 0 <= x < W and 0 <= y < H:
        o = (y * W + x) * 2
        new_raw[o] = 0x00 if black else 0xFF
        new_raw[o+1] = 0x00 if black else 0xFF

def fill_rect(x, y, w, h, black=True):
    for yy in range(y, y + h):
        for xx in range(x, x + w): set_px(xx, yy, black)

# Cat & dan 6 icon zin sac net vao vi tri moi
blit_crop(7, 191, 103, 45, 7, 22)      # Music (103x45) -> tren trai 1
blit_crop(7, 275, 103, 45, 7, 106)     # Anki Mini (103x45) -> tren trai 2
blit_crop(6, 106, 45, 45, 22, 192)     # E-book -> hang 1 cot 1
blit_crop(129, 275, 45, 45, 97, 192)   # Folder -> hang 1 cot 2
blit_crop(189, 191, 45, 45, 172, 192)  # Bluetooth -> hang 1 cot 3
blit_crop(189, 275, 45, 45, 56, 276)   # Setting -> hang 2 cot 1

# Ve icon Retro Game (45x45) dong bo phong cach khung bo goc cua BF01 tai (139, 276)
gx, gy = 139, 276
# Khung ngoai bo goc 2px
fill_rect(gx+4, gy, 37, 2); fill_rect(gx+4, gy+43, 37, 2)
fill_rect(gx, gy+4, 2, 37); fill_rect(gx+43, gy+4, 2, 37)
for dx, dy in [(2,1),(3,1),(1,2),(1,3),(41,1),(42,1),(43,2),(43,3),
               (2,43),(3,43),(1,42),(1,41),(41,43),(42,43),(43,42),(43,41)]:
    fill_rect(gx+dx, gy+dy, 2, 2)
# Tay cam game (D-pad trai + 2 nut A/B phai)
fill_rect(gx+8, gy+15, 29, 15)
fill_rect(gx+10, gy+13, 25, 19)
fill_rect(gx+11, gy+21, 9, 3, False)   # D-pad ngang (trang)
fill_rect(gx+14, gy+18, 3, 9, False)   # D-pad doc (trang)
fill_rect(gx+26, gy+22, 3, 3, False)   # Nut B
fill_rect(gx+31, gy+18, 3, 3, False)   # Nut A

# Chuyen RGB565 sang den/trang tinh khiet cho E-Ink (vua sac net vua nen LZ4 cuc nho)
for o in range(0, len(new_raw), 2):
    px = new_raw[o] | (new_raw[o+1] << 8)
    r, g, b = (px >> 11) & 31, (px >> 5) & 63, px & 31
    lum = (r * 8 + g * 4 + b * 8)
    if lum < 380: new_raw[o] = 0x00; new_raw[o+1] = 0x00
    else: new_raw[o] = 0xFF; new_raw[o+1] = 0xFF

comp = lz4_enc(bytes(new_raw))
assert lz4_dec(comp) == bytes(new_raw), "LZ4 roundtrip mismatch!"
pic1_new = struct.pack("<HH", W, H) + comp
print(f"New PIC1 LZ4 size = {len(pic1_new)} B (stock slot = 2537 B)")
pic1_new_off = None
if len(pic1_new) <= 2537:
    res[0x3c0 : 0x3c0 + 2537] = pic1_new + b"\x00" * (2537 - len(pic1_new))
    struct.pack_into("<I", res, 0x14, (0x0e << 24) | len(pic1_new))
else:
    while len(res) % 4: res.append(0)
    pic1_new_off = len(res)
    res.extend(pic1_new)
    struct.pack_into("<II", res, 0x10, pic1_new_off, (0x0e << 24) | len(pic1_new))
    print(f"  Appended PIC1 at end of launcher.res: 0x{pic1_new_off:x}")

# --- 3. Patch launcher.sty khop 100% toa do 8 icon moi & day 3 nut thua ra ngoai ---
sty = bytearray(open("unpacked_sdfs_k/launcher.sty", "rb").read())
def set_rect(hid, x, y, w=None, h=None):
    p = sty.find(struct.pack("<I", hid))
    assert p != -1, f"Missing hash 0x{hid:08x}"
    struct.pack_into("<hh", sty, p + 12, x, y)
    if w is not None: struct.pack_into("<h", sty, p + 16, w)
    if h is not None: struct.pack_into("<h", sty, p + 18, h)

if pic1_new_off is not None:
    p0 = sty.find(struct.pack("<I", 0x5cc5c430))
    struct.pack_into("<I", sty, p0 + 24, pic1_new_off + 4)

# 8 icon giu lai + nhan can giua chinh xac
set_rect(0x848010e6, 7, 22);     set_rect(0xaadb5685, 16, 71, 84, 16)    # Music
set_rect(0x1481c909, 7, 106);    set_rect(0xc13818ce, 16, 155, 84, 16)   # Anki Mini
set_rect(0x410aa5cf, 148, 155, 64, 16)                                   # System/Clock label
set_rect(0xee44df61, 22, 192);   set_rect(0xee0a653a, 10, 241, 70, 16)   # E-book
set_rect(0xcaa4fb37, 97, 192);   set_rect(0x80a9dc24, 85, 241, 70, 16)   # Folder
set_rect(0x5cc5c423, 172, 192);  set_rect(0x31fc20a6, 160, 241, 70, 16)  # Bluetooth
set_rect(0xbcec69c7, 56, 276);   set_rect(0xdfa294a0, 44, 325, 70, 16)   # Setting
set_rect(0x8e5dae3a, 139, 276);  set_rect(0xd18535ad, 127, 325, 70, 16)  # Retro Game

# 3 nut thua (Recorder, FM Radio, Calculator) day han ra ngoai man hinh
for h_hide in [0x2c3f5c02, 0x97204dab, 0x2a6c01fe, 0x7f161365, 0xd2199e0c, 0x3407d453]:
    set_rect(h_hide, 250, 370)

# --- 4. Dong goi sdfs_k.bin (giu 3 ngon ngu eng/zhc/zht + launcher.res & launcher.sty moi) ---
KEEP_EXT = {"eng", "zhc", "zht", "sty", "res", "txt", "bin", "png", "jpg"}
entries = []
for fn in sorted(os.listdir("unpacked_sdfs_k")):
    ext = fn.rsplit(".", 1)[-1] if "." in fn else ""
    if ext not in KEEP_EXT: continue
    p = f"unpacked_sdfs_k/{fn}"
    if fn == "launcher.res": data = bytes(res)
    elif fn == "launcher.sty": data = bytes(sty)
    elif fn.endswith(".zht"):
        app_name = fn[:-4]
        data = rebuild_res19(open(p, "rb").read(), VI_MAP.get(app_name, {}))
    elif fn in ("common.eng", "common.zhc"):
        data = rebuild_res19(open(p, "rb").read(), {"STR165": "Tiếng Việt"})
    elif fn in ("launcher.eng", "launcher.zhc"):
        data = rebuild_res19(open(p, "rb").read(), {"STR10": "Anki Mini", "STR8": "Retro Game", "STR2": "", "STR3": "", "STR9": ""})
    else:
        data = open(p, "rb").read()
    entries.append((fn, data))

sdfs_k_img = sdfs_pack(entries)
sdfs_k_pad = sdfs_k_img + b"\xff" * ((-len(sdfs_k_img)) % 4096)
open("bf01_sdfs_k_custom.bin", "wb").write(sdfs_k_pad)
print(f"Built bf01_sdfs_k_custom.bin: {len(sdfs_k_pad):,} B ({len(entries)} files)")

# --- 5. Dong goi ext_nor v2 (font goc + 90 chu Viet) ---
ext_entries = [("sdfs.txt", open("unpacked_ext_nor/sdfs.txt", "rb").read())]
for fn in ["sans12.font", "sans14.font", "sans16.font", "sans18.font", "sans20.font"]:
    ext_entries.append((fn, open(f"custom_ext_nor_v2/{fn}", "rb").read()))
ext_img = sdfs_pack(ext_entries)
ext_pad = ext_img + b"\xff" * ((-len(ext_img)) % 4096)
open("bf01_ext_nor_custom_v2.bin", "wb").write(ext_pad)
print(f"Built bf01_ext_nor_custom_v2.bin: {len(ext_pad):,} B")

# --- 6. Nap ca 2 phan vung qua USB ADFU + verify 100% SHA256 + tu dong reboot (rr) ---
dev = usb.core.find(idVendor=0x10d6, idProduct=0x10d6)
assert dev is not None, "Khong thay 10d6:10d6! Hay dua may vao ADFU truoc."
sess = P.LoaderSession(cli.UsbLink(dev))
def w_sto(addr, data): return sess.cmd_raw(P.command("ws", address=addr, length=len(data)), data)
def r_sto(addr, n):    return sess.read_cmd(P.command("rs", address=addr, length=n), n)
def w_mem(addr, data): return sess.cmd_raw(P.command("wm", address=addr, length=len(data)), data)
def r_mem(addr, n):    return sess.read_cmd(P.command("rm", address=addr, length=n), n)

# 6A. Nap ext_nor (Font v2, unencrypted SPI2)
print("\n[1/2] Flashing Font v2 to ext_nor (SPI2)...")
sess.cmd_raw(P.command("is", sub=3))
t0 = time.time()
for off in range(0, len(ext_pad), 65536):
    sess.cmd_raw(P.command("es", address=off, length=65536))
for off in range(0, len(ext_pad), 4096):
    w_sto(off, ext_pad[off:off+4096])
got_ext = b"".join(r_sto(off, 4096) for off in range(0, len(ext_pad), 4096))
assert hashlib.sha256(got_ext).hexdigest() == hashlib.sha256(ext_pad).hexdigest(), "EXT_NOR VERIFY FAILED!"
print(f"  ext_nor OK! 100% SHA256 verified in {time.time()-t0:.1f}s")

# 6B. Nap sdfs_k.bin (Home 8 icon, encrypted SPI0 @ 0x337000, 32-byte chunks)
print("\n[2/2] Flashing Home 8-icon sdfs_k.bin to spinor0 @ 0x337000...")
sess.cmd_raw(P.command("is", sub=0))
orig_w = r_mem(0x010155ac, 4)
assert orig_w[2:4] == b"\x06\xd0", f"Unexpected adfus_u bytes: {orig_w.hex()}"
t0 = time.time()
try:
    w_mem(0x010155ac, orig_w[:2] + b"\x00\xbf")
    BASE = 0x337000
    for off in range(0, len(sdfs_k_pad), 4096):
        sess.cmd_raw(P.command("es", address=BASE + off, length=4096))
        blk = sdfs_k_pad[off:off+4096]
        for sub in range(0, 4096, 32):
            w_sto(BASE + off + sub, blk[sub:sub+32])
finally:
    w_mem(0x010155ac, orig_w)

# Verify 100% XIP readback
def r32(a): return struct.unpack("<I", r_mem(a, 4))[0]
def w32(a, v): w_mem(a, struct.pack("<I", v))
c0, r0, sc, ctl, m0, m1 = r32(0x40001004), r32(0x40000000), r32(0x40014000), r32(0x40028000), r32(0x40010338), r32(0x4001033c)
try:
    w32(0x40001004, c0 | 0x100); w32(0x40000000, r0 | 0x100)
    w32(0x40014000, 0x21); w32(0x40014004, 1)
    w32(0x40028000, (ctl | 0x20301000) & ~0x100)
    w32(0x40010338, 0x10200000); w32(0x4001033c, BASE); w32(0x40014004, 1)
    got_k = b"".join(r_mem(0x10200000 + off, 4096) for off in range(0, len(sdfs_k_pad), 4096))
finally:
    w32(0x40028000, ctl); w32(0x40010338, m0); w32(0x4001033c, m1); w32(0x40014000, sc); w32(0x40001004, c0); w32(0x40000000, r0)

assert hashlib.sha256(got_k).hexdigest() == hashlib.sha256(sdfs_k_pad).hexdigest(), "SDFS_K XIP VERIFY FAILED!"
print(f"  sdfs_k OK! 100% XIP SHA256 verified in {time.time()-t0:.1f}s")

# 6C. Tu dong khoi dong lai may (khong can rut pin!)
sess.cmd_raw(P.command("rr"))
print("\nDONE! Da gui lenh reboot (rr) — may dang tu khoi dong lai.")

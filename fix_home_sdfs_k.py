import hashlib, os, struct, time, usb.core, usb.util
from actions_adfu import protocol as P, cli, firmware as F

# Load VI_MAP, rebuild_res19, sdfs_pack tu build_flash_vi.py
src = open("build_flash_vi.py", encoding="utf-8").read().split("# 1. Build sdfs_k_custom")[0]
ns = {"struct": struct, "F": F}
exec(src, ns)
VI_MAP, rebuild_res19, sdfs_pack = ns["VI_MAP"], ns["rebuild_res19"], ns["sdfs_pack"]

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

def lz4_hc(src):
    n = len(src); out = bytearray(); ht = {}
    anchor = 0; i = 0; mflimit = n - 12; matchlimit = n - 5
    while i < mflimit:
        key = src[i:i+4]
        cands = ht.get(key)
        best_ml, best_ref = 3, -1
        if cands:
            for ref in reversed(cands):
                if i - ref > 0xFFFF: break
                if src[ref:ref+4] == key:
                    ml = 4
                    while i + ml < matchlimit and src[ref + ml] == src[i + ml]:
                        ml += 1
                    if ml > best_ml:
                        best_ml, best_ref = ml, ref
                        if ml >= 512: break
            cands.append(i)
            if len(cands) > 24: del cands[0]
        else:
            ht[key] = [i]
        if best_ref >= 0:
            lit = i - anchor
            out.append((min(lit, 15) << 4) | min(best_ml - 4, 15))
            if lit >= 15:
                rem = lit - 15
                while rem >= 255: out.append(255); rem -= 255
                out.append(rem)
            out.extend(src[anchor:i])
            off = i - best_ref
            out.append(off & 0xFF); out.append(off >> 8)
            if best_ml - 4 >= 15:
                rem = best_ml - 19
                while rem >= 255: out.append(255); rem -= 255
                out.append(rem)
            end = min(i + best_ml, mflimit)
            for k in range(i + 1, end):
                kk = src[k:k+4]
                c = ht.setdefault(kk, []); c.append(k)
                if len(c) > 24: del c[0]
            i += best_ml; anchor = i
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

# 1. Tao PIC1 8 icon den/trang sac net, nen LZ4-HC <= 2537 B ghi tai cho
res = bytearray(open("unpacked_sdfs_k/launcher.res", "rb").read())
old_raw = lz4_dec(bytes(res[0x3c0+4 : 0x3c0+2537]))
W, H = 240, 360
new_raw = bytearray(b"\xff" * (W * H * 2))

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

blit_crop(7, 191, 103, 45, 7, 22)      # Music
blit_crop(7, 275, 103, 45, 7, 106)     # Anki Mini
blit_crop(6, 106, 45, 45, 22, 192)     # E-book
blit_crop(129, 275, 45, 45, 97, 192)   # Folder
blit_crop(189, 191, 45, 45, 172, 192)  # Bluetooth
blit_crop(189, 275, 45, 45, 56, 276)   # Setting

# Icon Retro Game (45x45) tai (139, 276)
gx, gy = 139, 276
fill_rect(gx+4, gy, 37, 2); fill_rect(gx+4, gy+43, 37, 2)
fill_rect(gx, gy+4, 2, 37); fill_rect(gx+43, gy+4, 2, 37)
for dx, dy in [(2,1),(3,1),(1,2),(1,3),(41,1),(42,1),(43,2),(43,3),
               (2,43),(3,43),(1,42),(1,41),(41,43),(42,43),(43,42),(43,41)]:
    fill_rect(gx+dx, gy+dy, 2, 2)
fill_rect(gx+8, gy+15, 29, 15); fill_rect(gx+10, gy+13, 25, 19)
fill_rect(gx+11, gy+21, 9, 3, False); fill_rect(gx+14, gy+18, 3, 9, False)
fill_rect(gx+26, gy+22, 3, 3, False); fill_rect(gx+31, gy+18, 3, 3, False)

# Ep ve den/trang 100% (0x0000 / 0xFFFF)
for o in range(0, len(new_raw), 2):
    px = new_raw[o] | (new_raw[o+1] << 8)
    r, g, b = (px >> 11) & 31, (px >> 5) & 63, px & 31
    if (r * 8 + g * 4 + b * 8) < 380: new_raw[o] = 0; new_raw[o+1] = 0
    else: new_raw[o] = 0xFF; new_raw[o+1] = 0xFF

comp = lz4_hc(bytes(new_raw))
assert lz4_dec(comp) == bytes(new_raw), "LZ4 roundtrip mismatch!"
pic1_new = struct.pack("<HH", W, H) + comp
print(f"New PIC1 LZ4-HC size = {len(pic1_new)} B (stock slot = 2537 B)")
pic1_new_off = None
if len(pic1_new) <= 2537:
    res[0x3c0 : 0x3c0 + 2537] = pic1_new + b"\x00" * (2537 - len(pic1_new))
    struct.pack_into("<I", res, 0x14, (0x0e << 24) | len(pic1_new))
else:
    while len(res) % 4: res.append(0)
    pic1_new_off = len(res)
    res.extend(pic1_new)
    struct.pack_into("<II", res, 0x10, pic1_new_off, (0x0e << 24) | len(pic1_new))

# 2. Patch launcher.sty: 8 icon giu lai + 3 nut thua cat gon TRONG khung 240x360 (khong gay cuon!)
sty = bytearray(open("unpacked_sdfs_k/launcher.sty", "rb").read())
def set_rect(hid, x, y, w=None, h=None):
    p = sty.find(struct.pack("<I", hid))
    assert p != -1, f"Missing hash 0x{hid:08x}"
    struct.pack_into("<hh", sty, p + 12, x, y)
    if w is not None: struct.pack_into("<h", sty, p + 16, w)
    if h is not None: struct.pack_into("<h", sty, p + 18, h)

if pic1_new_off is not None: struct.pack_into("<I", sty, sty.find(struct.pack("<I", 0x5cc5c430)) + 24, pic1_new_off + 4)
set_rect(0x848010e6, 7, 22);     set_rect(0xaadb5685, 16, 71, 84, 16)    # Music
set_rect(0x1481c909, 7, 106);    set_rect(0xc13818ce, 16, 155, 84, 16)   # Anki Mini
set_rect(0x410aa5cf, 148, 155, 64, 16)                                   # System/Clock
set_rect(0xee44df61, 22, 192);   set_rect(0xee0a653a, 10, 241, 70, 16)   # E-book
set_rect(0xcaa4fb37, 97, 192);   set_rect(0x80a9dc24, 85, 241, 70, 16)   # Folder
set_rect(0x5cc5c423, 172, 192);  set_rect(0x31fc20a6, 160, 241, 70, 16)  # Bluetooth
set_rect(0xbcec69c7, 56, 276);   set_rect(0xdfa294a0, 44, 325, 70, 16)   # Setting
set_rect(0x8e5dae3a, 139, 276);  set_rect(0xd18535ad, 127, 325, 70, 16)  # Retro Game

# 3 nut thua de o goc phai duoi (194, 314) -> 194+45=239 < 240, 314+45=359 < 360 (KHONG gay scroll!)
for h_btn in [0x2c3f5c02, 0x2a6c01fe, 0xd2199e0c]:
    set_rect(h_btn, 194, 314)
for h_lbl in [0x97204dab, 0x7f161365, 0x3407d453]:
    set_rect(h_lbl, 0, 0, 1, 1)

# 3. Dong goi sdfs_k.bin
KEEP_EXT = {"eng", "zhc", "zht", "sty", "res", "txt", "bin", "png", "jpg"}
entries = []
for fn in sorted(os.listdir("unpacked_sdfs_k")):
    ext = fn.rsplit(".", 1)[-1] if "." in fn else ""
    if ext not in KEEP_EXT: continue
    p = f"unpacked_sdfs_k/{fn}"
    if fn == "launcher.res": data = bytes(res)
    elif fn == "launcher.sty": data = bytes(sty)
    elif fn.endswith(".zht"): data = rebuild_res19(open(p, "rb").read(), VI_MAP.get(fn[:-4], {}))
    elif fn in ("common.eng", "common.zhc"): data = rebuild_res19(open(p, "rb").read(), {"STR165": "Tiếng Việt"})
    elif fn in ("launcher.eng", "launcher.zhc"):
        data = rebuild_res19(open(p, "rb").read(), {"STR10": "Anki Mini", "STR8": "Retro Game", "STR2": "", "STR3": "", "STR9": ""})
    else: data = open(p, "rb").read()
    entries.append((fn, data))

sdfs_k_img = sdfs_pack(entries)
sdfs_k_pad = sdfs_k_img + b"\xff" * ((-len(sdfs_k_img)) % 4096)
open("bf01_sdfs_k_custom.bin", "wb").write(sdfs_k_pad)
print(f"Built bf01_sdfs_k_custom.bin: {len(sdfs_k_pad):,} B")

# 4. Tu dong chuyen 10d6:b00b -> 10d6:10d6 va bom adfus_u.bin neu can
dev_msc = usb.core.find(idVendor=0x10d6, idProduct=0xb00b)
if dev_msc is not None:
    cfg = dev_msc.get_active_configuration()
    eps = [e for intf in cfg for e in intf if usb.util.endpoint_type(e.bmAttributes) == usb.util.ENDPOINT_TYPE_BULK]
    P.EP_OUT = next(e.bEndpointAddress for e in eps if usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT)
    P.EP_IN  = next(e.bEndpointAddress for e in eps if usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_IN)
    try: cli.cmd_switch(type("A", (), {"wait": 5})())
    except Exception: pass
    P.EP_OUT, P.EP_IN = 0x02, 0x81
    time.sleep(2)

dev = usb.core.find(idVendor=0x10d6, idProduct=0x10d6)
assert dev is not None, "Khong thay 10d6:10d6! Hay cam cap USB vao may."
link = cli.UsbLink(dev)
# Bom adfus_u.bin vao 0x01010000
try:
    rom = P.RomSession(link)
    blob = open("extracted/adfus_u.bin", "rb").read()
    pad = blob + b"\x00" * ((-len(blob)) % 512)
    rom.write_ram(0x01010000, pad, 4096)
    assert rom.read_ram(0x01010000, len(pad))[:len(blob)] == blob
    rom.run(0x01010001)
    time.sleep(0.2)
    P.LoaderSession(link).connect_usb()
    print("adfus_u.bin started in RAM!")
except Exception as e:
    print(f"Note: skipping ROM upload ({e}), assuming adfus_u already running")

sess = P.LoaderSession(link)
def w_sto(a, d): return sess.cmd_raw(P.command("ws", address=a, length=len(d)), d)
def w_mem(a, d): return sess.cmd_raw(P.command("wm", address=a, length=len(d)), d)
def r_mem(a, n): return sess.read_cmd(P.command("rm", address=a, length=n), n)
def r32(a): return struct.unpack("<I", r_mem(a, 4))[0]
def w32(a, v): w_mem(a, struct.pack("<I", v))

# 5. Flash sdfs_k.bin @ 0x337000 (32-byte encrypted chunks) + verify 100% XIP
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

c0, r0, sc, ctl = r32(0x40001004), r32(0x40000000), r32(0x40014000), r32(0x40028000)
try:
    w32(0x40001004, c0 | 0x100); w32(0x40000000, r0 | 0x100); time.sleep(0.005)
    w32(0x40014000, 0x21); w32(0x40014004, 1); time.sleep(0.005)
    w32(0x40028000, (ctl | 0x20301000) & ~0x100)
    w32(0x40010338, 0x10200000); w32(0x4001033c, BASE)
    w32(0x40014004, 1); time.sleep(0.005)
    got = b"".join(r_mem(0x10200000 + o, 4096) for o in range(0, len(sdfs_k_pad), 4096))
finally:
    w32(0x40010338, 0); w32(0x4001033c, 0)
    w32(0x40028000, ctl); w32(0x40014000, sc); w32(0x40000000, r0); w32(0x40001004, c0)

assert hashlib.sha256(got).hexdigest() == hashlib.sha256(sdfs_k_pad).hexdigest(), "XIP VERIFY FAILED!"
print(f"100% XIP SHA256 VERIFIED in {time.time()-t0:.1f}s!")

# 6. Cortex-M4 Hardware SYSRESETREQ (SCB->AIRCR = 0x05FA0004) -> tu reboot cung khong can thao pin!
print("Triggering Cortex-M4 hardware reset (SCB->AIRCR = 0x05FA0004)...")
try:
    w32(0xE000ED0C, 0x05FA0004)
except Exception:
    pass
print("DONE! May dang tu khoi dong lai.")

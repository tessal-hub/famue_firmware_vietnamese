import hashlib, os, struct, subprocess, time, usb.core, usb.util
from actions_adfu import protocol as P, cli, firmware as F

# Load VI_MAP, rebuild_res19, sdfs_pack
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
                    while i + ml < matchlimit and src[ref + ml] == src[i + ml]: ml += 1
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
            for k in range(i + 1, min(i + 8, end)):
                kk = src[k:k+4]; c = ht.setdefault(kk, []); c.append(k)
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

# --- 1. Ve PIC1 240x360 E-Ink toi gian 8 o (nen LZ4 < 2537 B -> ghi tai cho 0x3c0!) ---
W, H = 240, 360
img = bytearray(b"\xff" * (W * H * 2))
def px(x, y, blk=True):
    if 0 <= x < W and 0 <= y < H:
        o = (y * W + x) * 2
        img[o] = 0 if blk else 0xFF; img[o+1] = 0 if blk else 0xFF
def rect(x, y, w, h, blk=True):
    for yy in range(y, y + h):
        for xx in range(x, x + w): px(xx, yy, blk)
def box(x, y, w, h):
    rect(x+3, y, w-6, 2); rect(x+3, y+h-2, w-6, 2)
    rect(x, y+3, 2, h-6); rect(x+w-2, y+3, 2, h-6)
    pass
def line(x0, y0, x1, y1, t=2):
    steps = max(abs(x1-x0), abs(y1-y0), 1)
    for k in range(steps + 1):
        rect(x0 + (x1-x0)*k//steps, y0 + (y1-y0)*k//steps, t, t)

# Card 1: Music (7, 22, 103, 45) - Not nhac + song am
box(7, 22, 103, 45)
rect(26, 32, 18, 3); rect(26, 32, 2, 18); rect(42, 32, 2, 16)
rect(20, 48, 8, 6); rect(36, 46, 8, 6)
for i, bh in enumerate([10, 18, 10, 18]):
    rect(62 + i*9, 44 - bh//2, 4, bh)

# Card 2: Anki Mini (7, 106, 103, 45) - The flashcard + sao
box(7, 106, 103, 45)
rect(20, 118, 22, 18); rect(22, 120, 18, 14, False)
rect(25, 114, 22, 18); rect(27, 116, 18, 14, False)
rect(30, 121, 12, 2); rect(30, 125, 8, 2)
# 3 dong the hoc gon ngang (nen LZ4 cuc nho)
rect(56, 120, 36, 3); rect(56, 127, 28, 3); rect(56, 134, 32, 3)

# Icon 3: E-book (22, 192, 45, 45)
box(22, 192, 45, 45)
rect(31, 203, 27, 23); rect(33, 205, 10, 19, False); rect(45, 205, 11, 19, False)
for y in (209, 214, 219): rect(35, y, 6, 2); rect(47, y, 7, 2)

# Icon 4: Folder (97, 192, 45, 45)
box(97, 192, 45, 45)
rect(106, 204, 11, 4); rect(106, 208, 27, 19); rect(108, 210, 23, 15, False)

# Icon 5: Bluetooth (172, 192, 45, 45)
box(172, 192, 45, 45)
rect(192, 202, 3, 25)
rect(195, 202, 7, 3); rect(200, 205, 3, 7); rect(188, 213, 15, 3)
rect(200, 216, 3, 8); rect(195, 224, 7, 3); rect(188, 206, 4, 3); rect(188, 220, 4, 3)

# Icon 6: Setting (56, 276, 45, 45)
box(56, 276, 45, 45)
rect(70, 290, 17, 17); rect(74, 294, 9, 9, False)
rect(76, 286, 5, 4); rect(76, 307, 5, 4); rect(66, 296, 4, 5); rect(87, 296, 4, 5)

# Icon 7: Retro Game (139, 276, 45, 45)
box(139, 276, 45, 45)
rect(147, 291, 29, 15); rect(149, 289, 25, 19)
rect(150, 297, 9, 3, False); rect(153, 294, 3, 9, False)
rect(165, 298, 3, 3, False); rect(170, 294, 3, 3, False)

comp = lz4_hc(bytes(img))
assert lz4_dec(comp) == bytes(img), "LZ4 mismatch!"
pic1_new = struct.pack("<HH", W, H) + comp
print(f"New clean PIC1 LZ4 size = {len(pic1_new)} B (stock slot = 2537 B)")
assert len(pic1_new) <= 2537, f"PIC1 > 2537 B ({len(pic1_new)} B)!"

res = bytearray(open("unpacked_sdfs_k/launcher.res", "rb").read())
res[0x3c0 : 0x3c0 + 2537] = pic1_new + b"\x00" * (2537 - len(pic1_new))
struct.pack_into("<I", res, 0x14, (0x0e << 24) | len(pic1_new))

# --- 2. Patch launcher.sty (8 o thang hang, 3 nut thua cat gon trong 240x360) ---
sty = bytearray(open("unpacked_sdfs_k/launcher.sty", "rb").read())
def set_rect(hid, x, y, w=None, h=None):
    p = sty.find(struct.pack("<I", hid))
    assert p != -1
    struct.pack_into("<hh", sty, p + 12, x, y)
    if w is not None: struct.pack_into("<h", sty, p + 16, w)
    if h is not None: struct.pack_into("<h", sty, p + 18, h)

set_rect(0x848010e6, 7, 22);     set_rect(0xaadb5685, 16, 71, 84, 16)
set_rect(0x1481c909, 7, 106);    set_rect(0xc13818ce, 16, 155, 84, 16)
set_rect(0x410aa5cf, 148, 155, 64, 16)
set_rect(0xee44df61, 22, 192);   set_rect(0xee0a653a, 10, 241, 70, 16)
set_rect(0xcaa4fb37, 97, 192);   set_rect(0x80a9dc24, 85, 241, 70, 16)
set_rect(0x5cc5c423, 172, 192);  set_rect(0x31fc20a6, 160, 241, 70, 16)
set_rect(0xbcec69c7, 56, 276);   set_rect(0xdfa294a0, 44, 325, 70, 16)
set_rect(0x8e5dae3a, 139, 276);  set_rect(0xd18535ad, 127, 325, 70, 16)
for h_btn in [0x2c3f5c02, 0x2a6c01fe, 0xd2199e0c]: set_rect(h_btn, 194, 314)
for h_lbl in [0x97204dab, 0x7f161365, 0x3407d453]: set_rect(h_lbl, 0, 0, 1, 1)

# --- 3. Dong goi sdfs_k.bin (giu du tat ca file ngon ngu goc + patch VI/EN/ZH de KHONG BAO GIO trang man!) ---
entries = []
for fn in sorted(os.listdir("unpacked_sdfs_k")):
    p = f"unpacked_sdfs_k/{fn}"
    if fn == "launcher.res": data = bytes(res)
    elif fn == "launcher.sty": data = bytes(sty)
    elif fn.endswith(".zht"): data = rebuild_res19(open(p, "rb").read(), VI_MAP.get(fn[:-4], {}))
    elif fn in ("common.eng", "common.zhc"): data = rebuild_res19(open(p, "rb").read(), {"STR165": "Tiếng Việt"})
    elif fn.startswith("launcher.") and not fn.endswith((".res", ".sty", ".zht")) and open(p, "rb").read(4) == b"RES\x19":
        data = rebuild_res19(open(p, "rb").read(), {"STR10": "Anki Mini", "STR8": "Retro Game", "STR2": "", "STR3": "", "STR9": ""})
    else: data = open(p, "rb").read()
    entries.append((fn, data))

sdfs_k_img = sdfs_pack(entries)
sdfs_k_pad = sdfs_k_img + b"\xff" * ((-len(sdfs_k_img)) % 4096)
open("bf01_sdfs_k_custom.bin", "wb").write(sdfs_k_pad)
print(f"Built bf01_sdfs_k_custom.bin: {len(sdfs_k_pad):,} B ({len(entries)} files)")

# --- 4. Tu dong chuyen 10d6:b00b -> 10d6:10d6, bom adfus_u.bin, nap sdfs_k.bin, verify XIP & hardware reset ---
orig_out, orig_in = P.EP_OUT, P.EP_IN
dev_msc = usb.core.find(idVendor=0x10d6, idProduct=0xb00b)
if dev_msc is not None:
    cfg = dev_msc.get_active_configuration()
    eps = [e for intf in cfg for e in intf if usb.util.endpoint_type(e.bmAttributes) == usb.util.ENDPOINT_TYPE_BULK]
    P.EP_OUT = next(e.bEndpointAddress for e in eps if usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT)
    P.EP_IN  = next(e.bEndpointAddress for e in eps if usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_IN)
    try: cli.cmd_switch(type("A", (), {"wait": 5})())
    except Exception: pass
    P.EP_OUT, P.EP_IN = orig_out, orig_in
    time.sleep(1.5)

dev = usb.core.find(idVendor=0x10d6, idProduct=0x10d6)
assert dev is not None, "Khong thay 10d6:10d6!"
dev.reset(); time.sleep(0.5)
dev = usb.core.find(idVendor=0x10d6, idProduct=0x10d6)
link = cli.UsbLink(dev)

rom = P.RomSession(link)
blob = open("extracted/adfus_u.bin", "rb").read()
pad = blob + b"\x00" * ((-len(blob)) % 512)
rom.write_ram(0x01010000, pad, 4096)
assert rom.read_ram(0x01010000, len(pad))[:len(blob)] == blob, "Loader readback mismatch!"
rom.run(0x01010001); time.sleep(0.2)
sess = P.LoaderSession(link)
print("adfus_u running:", sess.connect_usb().hex(" "))

def w_sto(a, d): return sess.cmd_raw(P.command("ws", address=a, length=len(d)), d)
def w_mem(a, d): return sess.cmd_raw(P.command("wm", address=a, length=len(d)), d)
def r_mem(a, n): return sess.read_cmd(P.command("rm", address=a, length=n), n)
def r32(a): return struct.unpack("<I", r_mem(a, 4))[0]
def w32(a, v): w_mem(a, struct.pack("<I", v))

sess.cmd_raw(P.command("is", sub=0))
orig_w = r_mem(0x010155ac, 4)
assert orig_w[2:4] == b"\x06\xd0"
t0 = time.time()
try:
    w_mem(0x010155ac, orig_w[:2] + b"\x00\xbf")
    BASE = 0x337000
    for off in range(0, len(sdfs_k_pad), 4096):
        sess.cmd_raw(P.command("es", address=BASE + off, length=4096))
        blk = sdfs_k_pad[off:off+4096]
        for sub in range(0, 4096, 32): w_sto(BASE + off + sub, blk[sub:sub+32])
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
print(f"100% XIP SHA256 VERIFIED in {time.time()-t0:.1f}s! Rebooting via SCB->AIRCR...")
try: w32(0xE000ED0C, 0x05FA0004)
except Exception: pass

# --- 5. In nhanh 2 thong so cho buoc build C (Anki Mini + Retro Game + 3 ngon ngu) ---
app = open("bf01_app_plain.bin", "rb").read()
print("\n=== PROBE 1: Language submenu @ 0x100ed3d4..0x100ed430 ===")
for o in range(0xed3d4, 0xed434, 16):
    print(f"  0x{0x10000000+o:08x}: " + " ".join(f"{x:08x}" for x in struct.unpack_from("<4I", app, o)))
ve = struct.unpack_from("<3I", app, 0xeb0a0)
print(f"\n=== PROBE 2: study view_entry_t @ 0x100eb0a0 = {[hex(x) for x in ve]} ===")
if 0x10000000 <= ve[1] < 0x1019c000:
    st = (ve[1] - 0x10000000) & ~1
    out = subprocess.check_output([
        "arm-none-eabi-objdump", "-D", "-b", "binary", "-m", "arm", "-M", "force-thumb",
        "--adjust-vma=0x10000000", f"--start-address=0x{0x10000000+st:x}", f"--stop-address=0x{0x10000000+st+0x90:x}",
        "bf01_app_plain.bin"
    ], text=True)
    for l in out.splitlines():
        if l.strip().startswith("100"): print(" ", l)

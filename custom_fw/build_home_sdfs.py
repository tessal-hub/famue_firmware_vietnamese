#!/usr/bin/env python3
"""
Build clean, rock-solid bf01_sdfs_k_v2.bin for Famue BF01:
- Keeps launcher.res at exact stock size (10,708 B) and PIC2..PIC59 100% stock untouched!
- Replaces ONLY PIC1 (240x360) in-place at 0x3c0 (<= 2,537 B LZ4-HC, verified with real liblz4)
  using the exact stock 1-bit high-contrast (0xFFFF bg / 0x0000 crisp artwork) format
  proven to render cleanly with zero noise & zero pool0 OOM on hardware.
- Removes Dino Run game completely (PIC11 -> Công cụ / Tools), keeps Anki Mini in Hero slot.
- Updates launcher.sty positions (exact stock w, h) and Vietnamese/English launcher strings.
"""
import ctypes
import os
import struct
from PIL import Image, ImageDraw, ImageFont

W, H = 240, 360


def lz4_decompress_block(src: bytes) -> bytes:
    out = bytearray()
    i = 0
    n = len(src)
    while i < n:
        tok = src[i]
        i += 1
        lit = tok >> 4
        if lit == 15:
            while i < n:
                b = src[i]
                i += 1
                lit += b
                if b != 255:
                    break
        out.extend(src[i:i + lit])
        i += lit
        if i >= n:
            break
        off = src[i] | (src[i + 1] << 8)
        i += 2
        if off == 0:
            break
        mlen = (tok & 0x0F) + 4
        if (tok & 0x0F) == 15:
            while i < n:
                b = src[i]
                i += 1
                mlen += b
                if b != 255:
                    break
        start = len(out) - off
        for k in range(mlen):
            out.append(out[start + k])
    return bytes(out)


def lz4_hc(src: bytes) -> bytes:
    """Standard LZ4-HC raw block compressor respecting MFLIMIT=12 and LASTLITERALS=5."""
    n = len(src)
    out = bytearray()
    ht = {}
    anchor = 0
    i = 0
    mflimit = n - 12
    matchlimit = n - 5
    while i < mflimit:
        key = src[i:i + 4]
        cands = ht.get(key)
        best_ml, best_ref = 3, -1
        if cands:
            for ref in reversed(cands):
                if i - ref > 0xFFFF:
                    break
                if src[ref:ref + 4] == key:
                    ml = 4
                    while i + ml < matchlimit and src[ref + ml] == src[i + ml]:
                        ml += 1
                    if ml > best_ml:
                        best_ml, best_ref = ml, ref
                        if ml >= 512:
                            break
            cands.append(i)
            if len(cands) > 32:
                del cands[0]
        else:
            ht[key] = [i]

        if best_ref >= 0:
            lit = i - anchor
            out.append((min(lit, 15) << 4) | min(best_ml - 4, 15))
            if lit >= 15:
                rem = lit - 15
                while rem >= 255:
                    out.append(255)
                    rem -= 255
                out.append(rem)
            out.extend(src[anchor:i])
            off = i - best_ref
            out.append(off & 0xFF)
            out.append(off >> 8)
            if best_ml - 4 >= 15:
                rem = best_ml - 19
                while rem >= 255:
                    out.append(255)
                    rem -= 255
                out.append(rem)
            end = min(i + best_ml, mflimit)
            for k in range(i + 1, min(i + 16, end)):
                kk = src[k:k + 4]
                c = ht.setdefault(kk, [])
                c.append(k)
                if len(c) > 32:
                    del c[0]
            i += best_ml
            anchor = i
        else:
            i += 1

    lit = n - anchor
    out.append(min(lit, 15) << 4)
    if lit >= 15:
        rem = lit - 15
        while rem >= 255:
            out.append(255)
            rem -= 255
        out.append(rem)
    out.extend(src[anchor:])
    return bytes(out)


def verify_liblz4(comp: bytes, expected_raw: bytes):
    lz4 = ctypes.CDLL("liblz4.so.1")
    dst = ctypes.create_string_buffer(len(expected_raw))
    r = lz4.LZ4_decompress_safe(comp, dst, len(comp), len(expected_raw))
    assert r == len(expected_raw), f"liblz4 LZ4_decompress_safe failed: {r} != {len(expected_raw)}"
    assert dst.raw == expected_raw, "liblz4 decoded bytes mismatch!"


def sum32(data: bytes) -> int:
    pad = (-len(data)) % 4
    if pad:
        data += bytes(pad)
    return sum(struct.unpack(f"<{len(data) // 4}I", data)) & 0xFFFFFFFF


def sum32_full_words(data: bytes) -> int:
    n = len(data) // 4
    return sum(struct.unpack_from(f"<{n}I", data, 0)) & 0xFFFFFFFF


def parse_sdfs(path: str):
    data = open(path, "rb").read()
    n = struct.unpack_from("<I", data, 12)[0]
    out = {}
    order = []
    for i in range(1, n + 1):
        e = data[i * 32:(i + 1) * 32]
        off, size = struct.unpack_from("<II", e, 12)
        name = e[:12].split(b"\x00")[0].decode("latin1")
        out[name] = data[off:off + size]
        order.append(name)
    return order, out


def pack_sdfs(files_list) -> bytes:
    n = len(files_list)
    first = (n + 2) * 32
    cursor = first
    entries = []
    data = bytearray()
    for name, blob in files_list:
        pad = cursor - (first + len(data))
        data += bytes(pad) + blob
        entries.append((name, cursor, len(blob), blob))
        cursor = (cursor + len(blob) + 31) & ~31
    data += bytes(cursor - (first + len(data)))
    dirb = b"".join(
        name.encode("ascii").ljust(12, b"\x00") + struct.pack("<II", off, size) + bytes(8)
        + struct.pack("<I", sum32_full_words(blob))
        for name, off, size, blob in entries
    )
    head = b"sdfs.bin".ljust(12, b"\x00") + struct.pack("<II", n, cursor) + bytes(4) \
        + struct.pack("<II", sum32(dirb), sum32(bytes(data)))
    img = head + dirb + bytes(32) + bytes(data)
    if len(img) % 4096:
        img += b"\xff" * (4096 - (len(img) % 4096))
    return img


def parse_res19(blob: bytes):
    assert blob[:4] == b"RES\x19"
    hdr = blob[:16]
    cnt = struct.unpack_from("<H", blob, 4)[0]
    entries = []
    for i in range(cnt):
        eoff, esz, etype, ename_b = struct.unpack_from("<IHB9s", blob, 16 + i * 16)
        ename = ename_b.split(b"\x00")[0].decode("ascii", "replace")
        entries.append([ename, etype, blob[eoff:eoff + esz]])
    return hdr, entries


def build_res19(hdr: bytes, entries):
    cnt = len(entries)
    off = (16 + cnt * 16 + 3) & ~3
    dir_bytes = bytearray()
    data_bytes = bytearray()
    for ename, etype, payload in entries:
        cur_off = off + len(data_bytes)
        dir_bytes += struct.pack("<IHB9s", cur_off, len(payload), etype, ename.encode("ascii")[:9].ljust(9, b"\x00"))
        data_bytes += payload
        pad = (-len(data_bytes)) % 4
        if pad:
            data_bytes += bytes(pad)
    new_hdr = bytearray(hdr)
    struct.pack_into("<H", new_hdr, 4, cnt)
    return bytes(new_hdr) + bytes(dir_bytes) + bytes(off - (16 + len(dir_bytes))) + bytes(data_bytes)


def decode_pic_res(ed: bytes) -> Image.Image:
    w, h = struct.unpack_from("<HH", ed, 0)
    raw = lz4_decompress_block(ed[4:])
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            v = struct.unpack_from("<H", raw, (y * w + x) * 2)[0]
            px[x, y] = (
                ((v >> 11) & 0x1F) * 255 // 31,
                ((v >> 5) & 0x3F) * 255 // 63,
                (v & 0x1F) * 255 // 31,
            )
    return im


def draw_clean_pic1() -> Image.Image:
    """
    Draw crisp 1-bit high-contrast PIC1 (240x360, 0xFFFF bg / 0x0000 artwork)
    matching the exact stock hardware format (<= 2,537 B LZ4-HC).
    """
    im = Image.new("1", (W, H), 1)  # 1 = 0xFFFF (stock bg), 0 = 0x0000 (stock fg)
    d = ImageDraw.Draw(im)

    def card(x, y, w, h, r=8):
        d.rounded_rectangle([x, y, x + w - 1, y + h - 1], radius=r, outline=0, width=2)

    # 1. Hero Card 1: Music @ (10, 26, 103, 45)
    card(10, 26, 103, 45, r=10)
    # Double eighth-note + crisp equalizer bars
    d.rectangle([28, 36, 46, 39], fill=0)
    d.rectangle([28, 36, 30, 54], fill=0)
    d.rectangle([44, 36, 46, 52], fill=0)
    d.ellipse([22, 50, 31, 57], fill=0)
    d.ellipse([38, 48, 47, 55], fill=0)
    for idx, bh in enumerate([10, 18, 24, 16, 10]):
        bx = 60 + idx * 8
        by = 48 - bh // 2
        d.rectangle([bx, by, bx + 3, by + bh], fill=0)

    # 2. Hero Card 2: Từ điển / Dictionary @ (10, 104, 103, 45)
    card(10, 104, 103, 45, r=10)
    # Clean dictionary book + text lines
    d.rectangle([22, 114, 48, 138], outline=0, width=2)
    d.line([(35, 114), (35, 138)], fill=0, width=2)
    for yy in (120, 126, 132):
        d.line([(25, yy), (32, yy)], fill=0, width=2)
        d.line([(38, yy), (45, yy)], fill=0, width=2)
    d.rectangle([58, 118, 96, 121], fill=0)
    d.rectangle([58, 125, 88, 128], fill=0)
    d.rectangle([58, 132, 92, 135], fill=0)

    # 3. Row 1 Grid (y=184, 45x45): Tools, E-book, Files, Bluetooth
    # PIC11: Công cụ @ (12, 184) -> 2x2 utility grid
    card(12, 184, 45, 45, r=9)
    d.rectangle([22, 194, 32, 204], fill=0)
    d.rectangle([36, 194, 46, 204], outline=0, width=2)
    d.rectangle([22, 208, 32, 218], outline=0, width=2)
    d.rectangle([36, 208, 46, 218], fill=0)

    # PIC7: Đọc sách @ (69, 184) -> open book
    card(69, 184, 45, 45, r=9)
    d.rectangle([78, 195, 104, 217], outline=0, width=2)
    d.line([(91, 195), (91, 217)], fill=0, width=2)
    for yy in (200, 205, 210):
        d.line([(81, yy), (88, yy)], fill=0, width=2)
        d.line([(94, yy), (101, yy)], fill=0, width=2)

    # PIC10: Tệp tin @ (126, 184) -> folder
    card(126, 184, 45, 45, r=9)
    d.rectangle([135, 196, 147, 200], fill=0)
    d.rectangle([135, 200, 161, 217], outline=0, width=2)

    # PIC8: Bluetooth @ (183, 184)
    card(183, 184, 45, 45, r=9)
    d.line([(205, 194), (205, 218)], fill=0, width=2)
    d.line([(205, 194), (213, 200), (199, 212)], fill=0, width=2)
    d.line([(199, 200), (213, 212), (205, 218)], fill=0, width=2)

    # 4. Row 2 Grid (y=268, 45x45): Recorder, Alarm, FM Radio, Settings
    # PIC5: Ghi âm @ (12, 268) -> mic
    card(12, 268, 45, 45, r=9)
    d.rounded_rectangle([30, 277, 38, 292], radius=4, fill=0)
    d.arc([26, 282, 42, 296], start=0, end=180, fill=0, width=2)
    d.line([(34, 296), (34, 303)], fill=0, width=2)
    d.line([(28, 303), (40, 303)], fill=0, width=2)

    # PIC14: Báo thức @ (69, 268) -> alarm clock
    card(69, 268, 45, 45, r=9)
    d.ellipse([80, 280, 102, 302], outline=0, width=2)
    d.line([(91, 291), (91, 284)], fill=0, width=2)
    d.line([(91, 291), (97, 294)], fill=0, width=2)
    d.line([(79, 279), (84, 276)], fill=0, width=2)
    d.line([(98, 276), (103, 279)], fill=0, width=2)

    # PIC6: Đài FM @ (126, 268) -> radio
    card(126, 268, 45, 45, r=9)
    d.line([(137, 283), (156, 276)], fill=0, width=2)
    d.rectangle([135, 283, 161, 301], outline=0, width=2)
    d.ellipse([139, 287, 148, 296], outline=0, width=2)
    d.line([(151, 288), (157, 288)], fill=0, width=2)
    d.line([(151, 294), (157, 294)], fill=0, width=2)

    # PIC9: Cài đặt @ (183, 268) -> gear
    card(183, 268, 45, 45, r=9)
    d.ellipse([197, 282, 213, 298], outline=0, width=3)
    d.rectangle([203, 277, 207, 282], fill=0)
    d.rectangle([203, 298, 207, 303], fill=0)
    d.rectangle([192, 288, 197, 292], fill=0)
    d.rectangle([213, 288, 218, 292], fill=0)

    return im.convert("RGB")


def main():
    os.makedirs("custom_fw", exist_ok=True)
    order_p, files_p = parse_sdfs("bf01_sdfs_k_plain.bin")
    final_order, files_f = parse_sdfs("bf01_sdfs_k_final.bin")

    merged = {}
    for name in order_p:
        if name in files_f and name not in ("launcher.res", "launcher.sty", "launcher.eng", "launcher.zht"):
            merged[name] = files_f[name]
        else:
            merged[name] = files_p[name]

    # 1. Clean Vietnamese & English launcher strings (100% stock apps, NO custom apps)
    str_vi = [
        "Báo thức", "Bluetooth", "Tệp tin", "Đọc sách", "Từ điển",
        "Hình ảnh", "Đài FM", "Ghi âm", "Cài đặt", "Từ điển",
        "Đồng hồ", "Công cụ", "Nghe nhạc"
    ]
    str_en = [
        "Alarm", "Bluetooth", "Files", "E-book", "Dictionary",
        "Picture", "FM Radio", "Recorder", "Settings", "Dictionary",
        "Clock", "Tools", "Music"
    ]
    for lang_file, strs in [("launcher.zht", str_vi), ("launcher.eng", str_en)]:
        hdr, ents = parse_res19(files_p[lang_file])
        assert len(ents) == 13
        for i, s in enumerate(strs):
            ents[i][2] = s.encode("utf-8") + b"\x00"
        merged[lang_file] = build_res19(hdr, ents)

    # 2. Build clean 1-bit PIC1 <= 2,537 B and patch IN-PLACE into stock launcher.res!
    pic1_img = draw_clean_pic1()
    px = pic1_img.load()
    raw = bytearray(W * H * 2)
    o = 0
    for y in range(H):
        for x in range(W):
            v = 0xFFFF if px[x, y][0] > 127 else 0x0000
            raw[o] = v & 0xFF
            raw[o + 1] = v >> 8
            o += 2
    lz4 = ctypes.CDLL("liblz4.so.1")
    cbuf = ctypes.create_string_buffer(len(raw))
    clen = lz4.LZ4_compress_HC(bytes(raw), cbuf, len(raw), len(raw), 12)
    assert clen > 0, f"LZ4_compress_HC failed: {clen}"
    comp = cbuf.raw[:clen]
    verify_liblz4(comp, bytes(raw))
    pic1_new = struct.pack("<HH", W, H) + comp
    print(f"Clean PIC1 liblz4-HC(12) size = {len(pic1_new)} B (stock slot = 2537 B)")
    assert len(pic1_new) <= 2537, f"PIC1 too large ({len(pic1_new)} > 2537 B)!"

    res = bytearray(files_p["launcher.res"])
    assert len(res) == 10708
    # Patch PIC1 payload in-place at 0x3c0 (keeping PIC2..PIC59 100% byte-identical to stock!)
    res[0x3C0:0x3C0 + 2537] = pic1_new + b"\x00" * (2537 - len(pic1_new))
    # Fix header entry 0 cleanly: <IHB (off=0x3c0, sz=len(pic1_new), type=14) keeping ename="PIC1" intact!
    struct.pack_into("<IHB", res, 0x10, 0x3C0, len(pic1_new), 14)
    assert res[0x17:0x1B] == b"PIC1"
    merged["launcher.res"] = bytes(res)

    # Verify ALL 59 PICs in merged launcher.res against real liblz4!
    _, ev = parse_res19(merged["launcher.res"])
    assert len(ev) == 59
    lz4 = ctypes.CDLL("liblz4.so.1")
    for nm, tp, blob in ev:
        assert tp == 14, f"{nm} bad type {tp}"
        ww, hh = struct.unpack_from("<HH", blob, 0)
        dst = ctypes.create_string_buffer(ww * hh * 2)
        r = lz4.LZ4_decompress_safe(blob[4:], dst, len(blob) - 4, ww * hh * 2)
        assert r == ww * hh * 2, f"{nm} liblz4 failed: {r}"

    # 3. Patch launcher.sty:
    #    - Update ONLY PIC1 rl (at 0x50 + 32 = 0x70) and (x, y) of the 10 app buttons (exact stock w, h!)
    #    - Update Scene[0] 11 TXT widget positions (keeping stock 0xffffff color!)
    sty = bytearray(files_p["launcher.sty"])

    # Update PIC1 rl @ 0x70
    assert struct.unpack_from("<II", sty, 0x50 + 28) == (0x3C4, 2533)
    struct.pack_into("<I", sty, 0x50 + 32, len(comp))

    def set_xy(wid: int, x: int, y: int):
        p = sty.find(struct.pack("<I", wid))
        assert p != -1, f"Missing wid {hex(wid)}"
        struct.pack_into("<hh", sty, p + 12, x, y)

    set_xy(0x848010E6, 10, 26)    # PIC2  Music (103x45)
    set_xy(0x1481C909, 10, 104)   # PIC13 Anki Mini (103x45)
    set_xy(0x8E5DAE3A, 12, 184)   # PIC11 Công cụ (45x45)
    set_xy(0xEE44DF61, 69, 184)   # PIC7  Đọc sách (45x45)
    set_xy(0xCAA4FB37, 126, 184)  # PIC10 Tệp tin (45x45)
    set_xy(0x5CC5C423, 183, 184)  # PIC8  Bluetooth (45x45)
    set_xy(0x2C3F5C02, 12, 268)   # PIC5  Ghi âm (45x45)
    set_xy(0xD2199E0C, 69, 268)   # PIC14 Báo thức (45x45)
    set_xy(0x2A6C01FE, 126, 268)  # PIC6  Đài FM (45x45)
    set_xy(0xBCEC69C7, 183, 268)  # PIC9  Cài đặt (45x45)

    txt_layout = {
        0xAADB5685: (10,  74, 103, 18),  # Nghe nhạc
        0xC13818CE: (10, 152, 103, 18),  # Anki Mini
        0x410AA5CF: (129, 152, 103, 18), # Đồng hồ
        0xD18535AD: (4,   233, 61, 18),  # Công cụ
        0xEE0A653A: (61,  233, 61, 18),  # Đọc sách
        0x80A9DC24: (118, 233, 61, 18),  # Tệp tin
        0x31FC20A6: (175, 233, 61, 18),  # Bluetooth
        0x97204DAB: (4,   317, 61, 18),  # Ghi âm
        0x3407D453: (61,  317, 61, 18),  # Báo thức
        0x7F161365: (118, 317, 61, 18),  # Đài FM
        0xDFA294A0: (175, 317, 61, 18),  # Cài đặt
    }
    updated_txts = 0
    for off in range(0x280, 0x478, 36):
        t, wid, nxt, idx, x, y, w, h, f1, f2, u0, col = struct.unpack_from("<IIIIhhHHHHII", sty, off)
        assert t == 2
        if wid in txt_layout:
            nx, ny, nw, nh = txt_layout[wid]
            struct.pack_into("<IIIIhhHHHHII", sty, off, t, wid, nxt, idx, nx, ny, nw, nh, f1, f2, u0, col)
            updated_txts += 1
    assert updated_txts == 11
    merged["launcher.sty"] = bytes(sty)

    # 4. Pack bf01_sdfs_k_v2.bin cleanly
    out_list = [(nm, merged[nm]) for nm in final_order]
    sdfs_bytes = pack_sdfs(out_list)
    open("bf01_sdfs_k_v2.bin", "wb").write(sdfs_bytes)
    print(f"Built bf01_sdfs_k_v2.bin ({len(sdfs_bytes)} bytes, {len(out_list)} files)")

    # 5. Render true preview from packed launcher.res PIC1 + PIC15
    prev = decode_pic_res(ev[0][2])
    prev.paste(decode_pic_res(ev[14][2]), (129, 22))
    draw = ImageDraw.Draw(prev)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 12)
    labels = [
        (10, 74, 103, "Nghe nhạc"),
        (10, 152, 103, "Từ điển"),
        (129, 152, 103, "Đồng hồ"),
        (4, 233, 61, "Công cụ"),
        (61, 233, 61, "Đọc sách"),
        (118, 233, 61, "Tệp tin"),
        (175, 233, 61, "Bluetooth"),
        (4, 317, 61, "Ghi âm"),
        (61, 317, 61, "Báo thức"),
        (118, 317, 61, "Đài FM"),
        (175, 317, 61, "Cài đặt"),
    ]
    for lx, ly, lw, txt in labels:
        draw.text((lx + lw / 2, ly + 8), txt, fill=(0, 0, 0), font=font, anchor="mm")
    prev_path = "/home/pa/.gemini/antigravity-cli/brain/b9b2758d-86ca-4e98-b275-fa13f4287009/scratch/home_v2_preview.png"
    prev.save(prev_path)
    print(f"Saved preview: {prev_path}")


if __name__ == "__main__":
    main()

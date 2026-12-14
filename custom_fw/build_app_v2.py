#!/usr/bin/env python3
"""Build clean, 100% stock-stability debloated bf01_app_v2.bin for Famue BF01:
- 100% stock apps & stability (zero custom apps, zero code-island overwrites).
- Trims Settings -> Language menu @ 0x100ED3D4 to 3 languages:
    [English (1), Tiếng Việt (7 / zht slot), 简体中文 (0)].
- Relaxes popup_plistsrv free-space check @ 0x100272E4 (9MB -> 0MB) so stock
  'Update Playlist' works even when SD card is nearly full.
"""
import hashlib
import struct

BASE = 0x10000000


def patch_bytes(buf: bytearray, va: int, new_bytes: bytes, expected_orig: bytes):
    off = va - BASE
    cur = bytes(buf[off : off + len(expected_orig)])
    assert cur == expected_orig, (
        f"Mismatch at {hex(va)}: expected {expected_orig.hex()}, got {cur.hex()}"
    )
    buf[off : off + len(new_bytes)] = new_bytes


def main():
    plain = open("bf01_app_plain.bin", "rb").read()
    assert len(plain) == 0x19C000, f"Unexpected bf01_app_plain.bin size: {len(plain)}"
    out = bytearray(plain)

    # 1. Trim Language menu @ 0x100ED3D4 (8 items x 28 B) to [English (1), Tiếng Việt (7), 简体中文 (0)]
    lang_off = 0xED3D4
    assert struct.unpack_from("<I", plain, lang_off)[0] == 0xCDFE2C0A, "Unexpected lang table header"
    lang_items = [plain[lang_off + i * 28 : lang_off + (i + 1) * 28] for i in range(8)]
    out[lang_off : lang_off + 8 * 28] = lang_items[1] + lang_items[7] + lang_items[0] + b"\x00" * (5 * 28)

    # 2. Relax playlist rebuild free-space threshold (cmp r0, #9 -> cmp r0, #0)
    patch_bytes(out, 0x100272E4, bytes.fromhex("0028"), bytes.fromhex("0928"))

    assert len(out) == len(plain)
    out_path = "bf01_app_v2.bin"
    open(out_path, "wb").write(out)
    sha = hashlib.sha256(out).hexdigest()
    diffs = sum(1 for a, b in zip(plain, out) if a != b)
    print(f"Built {out_path} ({len(out):,} B, {diffs} changed bytes vs stock, SHA256={sha})")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Flash bf01_app_v2.bin (0x014000) & bf01_sdfs_k_v2.bin (0x337000) via Actions ADFU
using 32-byte PIO encrypted writes + full per-sector XIP slot-7 SHA256 verification
(exact proven method from build_flash_final.py / rescue_home_and_probe.py).
NEVER touches 0x000000..0x014000 (bootloader / param / recovery).
"""
import argparse
import hashlib
import os
import struct
import sys
import time
import usb.core
import usb.util
from actions_adfu import cli, firmware as F, protocol as P

APP_ADDR = 0x014000
APP_MAX = 0x19C000
SDFS_K_ADDR = 0x337000
SDFS_K_MAX = 0x0C8000
PATCH_ADDR = 0x010155AC


def switch_to_adfu() -> bool:
    if usb.core.find(idVendor=0x10D6, idProduct=0x10D6) is not None:
        return False
    orig_out, orig_in = P.EP_OUT, P.EP_IN
    dev_msc = usb.core.find(idVendor=0x10D6, idProduct=0xB00B)
    if dev_msc is not None:
        print("Detected 10d6:b00b (MSC), switching device to ADFU (10d6:10d6)...")
        if dev_msc.is_kernel_driver_active(0):
            dev_msc.detach_kernel_driver(0)
        usb.util.claim_interface(dev_msc, 0)
        cfg = dev_msc.get_active_configuration()
        eps = [
            e
            for intf in cfg
            for e in intf
            if usb.util.endpoint_type(e.bmAttributes) == usb.util.ENDPOINT_TYPE_BULK
        ]
        P.EP_OUT = next(
            e.bEndpointAddress
            for e in eps
            if usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT
        )
        P.EP_IN = next(
            e.bEndpointAddress
            for e in eps
            if usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_IN
        )
        try:
            link = cli.UsbLink(dev_msc)
            rom = P.RomSession(link)
            ident, st = rom.inquiry()
            print(f"Identify (0xCC): {ident!r} CSW={st}")
            link.write(P.cbw(rom._next(), 2, True, [0xCB]))
            _ = link.read(2)
            st = P.parse_csw(link.read(13))
            print(f"Switch (0xCB): CSW={st}. Rebooting to ADFU...")
        finally:
            P.EP_OUT, P.EP_IN = orig_out, orig_in
            usb.util.dispose_resources(dev_msc)
        cli.wait_for_rom(15, log=lambda m: print(m, flush=True))
        time.sleep(1.2)
        return True
    return False


def _upload_and_connect(dev):
    cfg = None
    try:
        cfg = dev.get_active_configuration()
    except Exception:
        cfg = None
    if cfg is None:
        dev.set_configuration()
    try:
        usb.util.claim_interface(dev, 0)
    except Exception:
        pass
    try:
        cli.drain(dev)
    except Exception:
        pass
    link = cli.UsbLink(dev)
    blob = open("extracted/adfus_u.bin", "rb").read()
    pad = blob + b"\x00" * ((-len(blob)) % 512)
    rom = P.RomSession(link)
    rom.write_ram(0x01010000, pad, 4096)
    assert rom.read_ram(0x01010000, len(pad))[: len(blob)] == blob, "adfus_u readback mismatch!"
    rom.run(0x01010001)
    time.sleep(0.3)
    sess = P.LoaderSession(link)
    info = sess.connect_usb()
    print(f"adfus_u connected: {info.hex(' ')}")
    return sess


def connect_loader():
    just_switched = switch_to_adfu()
    dev = usb.core.find(idVendor=0x10D6, idProduct=0x10D6)
    if dev is None:
        sys.exit("ERROR: Device 10d6:10d6 (ADFU) not found!")

    # 1. Only probe an already-running adfus_u session if we did NOT just reboot from MSC
    #    (sending a 16-byte LoaderSession 'gf' packet to a fresh BootROM desyncs CBW state).
    if not just_switched:
        try:
            link = cli.UsbLink(dev)
            sess = P.LoaderSession(link)
            try:
                dev.clear_halt(P.EP_OUT)
                dev.clear_halt(P.EP_IN)
            except Exception:
                pass
            gf = sess.read_cmd(P.command("gf", length=2), 2)
            print(f"adfus_u already active (gf={gf.hex(' ')})")
            return sess
        except Exception:
            pass

    # 2. Fresh BootROM -> configure & upload adfus_u.bin directly, with automatic USB-reset retry
    last_err = None
    for attempt in range(2):
        if attempt > 0:
            print(f"Retrying ADFU handshake after USB reset ({last_err})...", flush=True)
            try:
                usb.util.dispose_resources(dev)
                dev.reset()
            except Exception:
                pass
            time.sleep(1.0)
            dev = None
            for _ in range(25):
                dev = usb.core.find(idVendor=0x10D6, idProduct=0x10D6)
                if dev is not None:
                    break
                time.sleep(0.2)
            if dev is None:
                sys.exit(f"ERROR: Lost 10d6:10d6 after USB reset ({last_err})! Reconnect USB/reset device.")
        try:
            return _upload_and_connect(dev)
        except Exception as e:
            last_err = e
            try:
                usb.util.dispose_resources(dev)
            except Exception:
                pass

    sys.exit(
        f"ERROR: Cannot talk to 10d6:10d6 ({last_err}).\n"
        "Please unplug USB, hold Power ~8s to power off, then press Power (or plug USB) to enter ADFU, and re-run!"
    )


def flash_and_verify(sess, base_nor: int, data: bytes, label: str):
    assert base_nor >= 0x14000, f"Refusing write below 0x14000: {hex(base_nor)}"
    assert len(data) % 4096 == 0
    n_sec = len(data) // 4096

    def r_mem(a, n):
        return sess.read_cmd(P.command("rm", length=n, address=a), n)

    def w_mem(a, d):
        return sess.cmd_raw(P.command("wm", length=len(d), address=a), d)

    def w_sto(a, d):
        return sess.cmd_raw(P.command("ws", address=a, length=len(d)), d)

    def r32(a):
        return struct.unpack("<I", r_mem(a, 4))[0]

    def w32(a, v):
        w_mem(a, struct.pack("<I", v))

    orig_w = r_mem(PATCH_ADDR, 4)
    assert orig_w[2:4] == b"\x06\xd0", f"Unexpected adfus_u opcode @ 0x{PATCH_ADDR:08x}: {orig_w.hex()}"

    t0 = time.time()
    print(f"\n[FLASH] {label}: {len(data):,} B ({n_sec} sectors @ 0x{base_nor:06x}, 32B encrypted chunks)...")
    try:
        w_mem(PATCH_ADDR, orig_w[:2] + b"\x00\xbf")
        for i in range(n_sec):
            off = i * 4096
            sess.cmd_raw(P.command("es", address=base_nor + off, length=4096), timeout_ms=30000)
            blk = data[off : off + 4096]
            for sub in range(0, 4096, 32):
                w_sto(base_nor + off + sub, blk[sub : sub + 32])
            if (i + 1) % 32 == 0 or (i + 1) == n_sec:
                print(f"  wrote {i + 1}/{n_sec} sectors ({time.time() - t0:.1f}s)", flush=True)
    finally:
        w_mem(PATCH_ADDR, orig_w)

    print(f"[VERIFY] {label}: reading back {n_sec} sectors via XIP slot7 (0x10200000)...")
    c0, r0 = r32(0x40001004), r32(0x40000000)
    sc, ctl = r32(0x40014000), r32(0x40028000)
    m0, m1 = r32(0x40010338), r32(0x4001033C)
    rb = bytearray()
    try:
        w32(0x40001004, c0 | 0x100)
        w32(0x40000000, r0 | 0x100)
        time.sleep(0.005)
        w32(0x40014000, 0x21)
        w32(0x40014004, 1)
        time.sleep(0.005)
        w32(0x40028000, (ctl | 0x20301000) & ~0x100)

        for i in range(n_sec):
            off = i * 4096
            w32(0x40010338, 0x10200000)
            w32(0x4001033C, base_nor + off)
            w32(0x40014004, 1)
            got = r_mem(0x10200000, 4096)
            exp = data[off : off + 4096]
            if got != exp:
                raise AssertionError(
                    f"{label} XIP VERIFY FAILED @ 0x{base_nor + off:06x}! "
                    f"want={exp[:16].hex()} got={got[:16].hex()}"
                )
            rb += got
    finally:
        w32(0x40010338, m0)
        w32(0x4001033C, m1)
        w32(0x40028000, ctl)
        w32(0x40014000, sc)
        w32(0x40000000, r0)
        w32(0x40001004, c0)

    got_sha = hashlib.sha256(bytes(rb)).hexdigest()
    want_sha = hashlib.sha256(data).hexdigest()
    assert got_sha == want_sha
    print(f"  {label} 100% XIP SHA256 VERIFIED ({time.time() - t0:.1f}s): {got_sha}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-check", action="store_true", help="Verify image files offline without USB")
    ap.add_argument("--sdfs-only", action="store_true", help="Flash & XIP-verify only SDFS_K v2 (keep APP v2 as-is)")
    ap.add_argument("--app-only", action="store_true", help="Flash & XIP-verify only APP v2 (keep SDFS_K v2 as-is)")
    ap.add_argument("--app-file", default="bf01_app_v2.bin", help="Path to APP image (default: bf01_app_v2.bin)")
    args = ap.parse_args()

    app_v2 = open(args.app_file, "rb").read()
    sdfs_k_v2 = open("bf01_sdfs_k_v2.bin", "rb").read()
    assert len(app_v2) == APP_MAX, f"Bad {args.app_file} length: {len(app_v2)}"
    assert len(sdfs_k_v2) <= SDFS_K_MAX and len(sdfs_k_v2) % 4096 == 0
    assert os.path.exists("bf01_stock_4mb.bin.bak"), "Stock backup missing!"
    assert len(F.sdfs_entries(sdfs_k_v2)) == 101

    print(f"APP ({args.app_file}): {len(app_v2):,} B  SHA256={hashlib.sha256(app_v2).hexdigest()}")
    print(f"SDFS_K (bf01_sdfs_k_v2.bin): {len(sdfs_k_v2):,} B  SHA256={hashlib.sha256(sdfs_k_v2).hexdigest()}")
    if args.dry_check:
        print("Dry check OK.")
        return

    sess = connect_loader()
    sess.cmd_raw(P.command("is", sub=0))
    if args.sdfs_only:
        print("[SKIP] APP v2 (--sdfs-only)")
    else:
        flash_and_verify(sess, APP_ADDR, app_v2, "APP v2")
    if args.app_only:
        print("[SKIP] SDFS_K v2 (--app-only)")
    else:
        flash_and_verify(sess, SDFS_K_ADDR, sdfs_k_v2, "SDFS_K v2")

    print("\nRebooting device...")
    try:
        sess.cmd_raw(P.command("af", sub=1), timeout_ms=3000)
    except Exception:
        pass
    print("DONE! Flash & XIP verification complete.")


if __name__ == "__main__":
    main()

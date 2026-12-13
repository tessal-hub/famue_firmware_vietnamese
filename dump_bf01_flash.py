import hashlib, struct, sys, usb.core
from actions_adfu import protocol as P, cli

dev = usb.core.find(idVendor=0x10d6, idProduct=0x10d6)
assert dev is not None, "Khong thay 10d6:10d6!"
link = cli.UsbLink(dev)
loader = P.LoaderSession(link)

# 1. Doc Flash ID + Chip Info + Init Storage 0 (SPI0 NOR)
gf = loader.read_cmd(P.command("gf", length=2), 2)
ri = loader.read_cmd(P.command("ri", length=0x18), 0x18)
print(f"gf (Flash ID) : {gf.hex(' ')}")
print(f"ri (Chip Info): {ri.hex(' ')}")
loader.cmd_raw(P.command("is"))
print("sinit (is) OK! Testing 'rs' read at 0x00000000...")

# 2. Doc thu 4 KB dau tien tai 0x00000000
CHUNK = 4096
first = loader.read_cmd(P.command("rs", length=CHUNK, address=0), CHUNK)
print("First 64 bytes of Flash (0x00000000):")
for i in range(0, 64, 16):
    print(f"  {i:04x}: {first[i:i+16].hex(' ')}")

# Kiem tra xem 'rs' co gui kem 4 byte status (0xAA) phia sau khong
has_status = False
try:
    st_bytes = link.read(4, timeout_ms=300)
    if len(st_bytes) == 4:
        st, = struct.unpack("<I", st_bytes)
        print(f"Detected trailing status after 'rs': 0x{st:08x}")
        has_status = True
except Exception:
    print("No trailing status after 'rs' (raw data mode).")

# 3. Dump tron ven 4 MB (0x00400000) ra bf01_stock_4mb.bin
TOTAL = 4 * 1024 * 1024
DUMP_CHUNK = 0x10000  # 64 KB moi lan doc cho nhanh
with open("bf01_stock_4mb.bin", "wb") as f:
    f.write(first)
    # Doc not 60 KB con lai cua block 64 KB dau tien
    for off in range(CHUNK, DUMP_CHUNK, CHUNK):
        blk = loader.read_cmd(P.command("rs", length=CHUNK, address=off), CHUNK)
        if has_status:
            link.read(4, timeout_ms=5000)
        f.write(blk)
    # Doc tiep tu 64 KB den 4 MB
    for off in range(DUMP_CHUNK, TOTAL, DUMP_CHUNK):
        blk = loader.read_cmd(P.command("rs", length=DUMP_CHUNK, address=off), DUMP_CHUNK)
        if has_status:
            link.read(4, timeout_ms=5000)
        f.write(blk)
        if (off & 0x7FFFF) == 0:
            print(f"  Dumped {off // 1024} KB / {TOTAL // 1024} KB...")

data = open("bf01_stock_4mb.bin", "rb").read()
print(f"DONE! Saved bf01_stock_4mb.bin ({len(data)} bytes)")
print("SHA256:", hashlib.sha256(data).hexdigest())

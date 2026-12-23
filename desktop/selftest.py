# -*- coding: utf-8 -*-
"""Kiem tra tu dong phan loi (khong can giao dien). Chay: python desktop/selftest.py"""
import hashlib, struct, sys, tempfile, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import raw_core as rc

fails = 0


def ok(cond, msg):
    global fails
    print(("OK   " if cond else "FAIL ") + msg)
    fails += (not cond)


def tiff(dt, make, model, serial, endian="<", sub=None):
    """Tao mot khoi TIFF/EXIF nho: IFD0 (Make, Model, ExifPtr) + Exif IFD (DateTimeOriginal, SubSec?, BodySerial)."""
    E = endian
    strs = [s.encode() + b"\0" for s in (make, model, dt, serial)]
    if sub is not None:
        strs.append(sub.encode() + b"\0")
    n_exif = 3 if sub is not None else 2
    base = 50 + 2 + n_exif * 12 + 4
    offs, o = [], base
    for s in strs:
        offs.append(o); o += len(s)
    b = bytearray(o)
    b[0:4] = b"II*\0" if E == "<" else b"MM\0*"
    struct.pack_into(E + "I", b, 4, 8)
    struct.pack_into(E + "H", b, 8, 3)
    p = 10

    def ent(tag, typ, n, val):
        nonlocal p
        struct.pack_into(E + "HHII", b, p, tag, typ, n, val); p += 12

    def sent(tag, i):  # chuoi ngan hon hoac bang 4 byte thi ghi thang vao o gia tri (dung chuan EXIF)
        if len(strs[i]) <= 4:
            struct.pack_into(E + "HHI", b, p, tag, 2, len(strs[i])); b[p + 8:p + 8 + len(strs[i])] = strs[i]
            nonlocal_p(12)
        else:
            ent(tag, 2, len(strs[i]), offs[i])

    def nonlocal_p(n):
        nonlocal p
        p += n
    sent(0x010F, 0); sent(0x0110, 1); ent(0x8769, 4, 1, 50)
    struct.pack_into(E + "I", b, p, 0)
    struct.pack_into(E + "H", b, 50, n_exif)
    p = 52
    sent(0x9003, 2)
    if sub is not None:
        sent(0x9291, 4)
    sent(0xA431, 3)
    struct.pack_into(E + "I", b, p, 0)
    for s, of in zip(strs, offs):
        b[of:of + len(s)] = s
    return bytes(b)


A = lambda t: tiff(t, "Canon", "Canon EOS R5", "0001111")
B = lambda t: tiff(t, "NIKON CORPORATION", "NIKON Z 8", "0002222")

# 1) doc gio chup + ten may
t, src, cam = rc.capture_info(b"\xff" * 100 + A("2024:05:06 07:08:09"), 0)
ok((t.year, t.month, t.day, t.hour, t.minute, t.second, src, cam) == (2024, 5, 6, 7, 8, 9, "EXIF", "Canon EOS R5 #1111"), f"EXIF little-endian: {t} {cam}")
t, src, cam = rc.capture_info(b"junk" * 50 + tiff("2023:12:31 23:59:58", "SONY", "ILCE-7M4", "1234567", ">", "123456789"), 0)
ok(src == "EXIF" and t.microsecond == 123456 and cam == "SONY ILCE-7M4 #1234567", f"EXIF big-endian + giay le: {t} {cam}")
t, src, cam = rc.capture_info(b"II*\0" + b"\xff" * 40 + b"hello 2020:07:08 09:10:11 world 2019:01:02 03:04:05", 0)
ok(src == "EXIF" and t.year == 2020, "khoi hong -> roi xuong tim chuoi ngay gio")
t, src, cam = rc.capture_info(b"khong co gi ca" * 10, 1700000000)
ok(src == "Ngay sua file" or src.startswith("Ng"), "khong co EXIF -> dung ngay sua file")
ok(rc.capture_info(A("2024:02:30 01:02:03"), 1700000000)[1] != "EXIF", "ngay khong ton tai bi tu choi")
# kieu CR3 cua Canon: hang/dong may (CMT1) va gio chup (CMT2) nam o hai khoi TIFF khac nhau
cr3 = b"ftypcrx " + tiff("0000:00:00 00:00:00", "Canon", "Canon EOS R6", "") + b"\0" * 64 + tiff("2026:12:20 02:02:16", "", "", "", "<", "380")
t, src, cam = rc.capture_info(cr3, 0)
ok(src == "EXIF" and cam == "Canon EOS R6" and (t.hour, t.minute, t.second, t.microsecond) == (2, 2, 16, 380000), f"kieu CR3: gio o khoi sau, ten may o khoi truoc -> {cam} {t}")

# 2) ghep file, hai may, JPG trung ten
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / "shoot"; root.mkdir()
    (root / "IMG_0001.CR2").write_bytes(A("2024:06:01 10:00:00"))
    (root / "IMG_0001.JPG").write_bytes(B("2024:06:01 09:58:05"))   # JPG cua may B trung ten voi RAW cua may A
    (root / "IMG_0002.CR2").write_bytes(A("2024:06:01 10:00:10"))
    (root / "IMG_0002.xmp").write_text("<x/>")
    (root / "DSC_0007.NEF").write_bytes(B("2024:06:01 09:58:05"))
    (root / "DSC_0007.JPG").write_bytes(B("2024:06:01 09:58:06"))
    (root / "notes.txt").write_text("x")
    files, infos = rc.scan_folder(root)
    items = rc.group_items(files, infos, root)
    rows, err = rc.make_plan(items, "Anh", "1")
    d = {r["path"].name: r["new_path"].stem for r in rows}
    ok(err is None and len(rows) == 6, "6 file, bo qua notes.txt")
    ok(d["IMG_0001.CR2"] != d["IMG_0001.JPG"], "JPG may B khong bi gan nham vao RAW may A du trung ten")
    ok(d["DSC_0007.NEF"] == d["DSC_0007.JPG"], "JPG lech 1 giay van di cung RAW")
    ok(d["IMG_0002.CR2"] == d["IMG_0002.xmp"], ".xmp di theo RAW")
    ok(sorted({r["cam"] for r in rows}) == ["Canon EOS R5 #1111", "NIKON Z 8 #2222"], "nhan ra 2 may")
    first_cam = rows[0]["cam"]
    ok(first_cam.startswith("NIKON"), "chua chinh: may B (09:58) dung truoc may A (10:00)")
    rows2, _ = rc.make_plan(items, "Anh", "1", offsets={"NIKON Z 8 #2222": rc.parse_offset("+2:10")})
    ok(rows2[0]["cam"].startswith("Canon") and rows2[-1]["cam"].startswith("NIKON"), "sau +2:10 may B xep sau may A")
    ok([rc.parse_offset(x) for x in ("", "+2:10", "-1:00:00", "+130", "abc", "1:99")] == [0, 130, -3600, 130, None, None], "parse_offset")
    ok(rc.fmt_offset(130) == "+2:10" and rc.fmt_offset(-3600) == "-1:00:00" and rc.fmt_offset(0) == "", "fmt_offset")
    ok(rc.make_plan(items, "a/b", "1")[1] and rc.make_plan(items, "x", "9999")[1], "kiem tra ten khong hop le / vuot 9999")
    # 3) doi ten + hoan tac
    before = sorted(p.name for p in root.iterdir())
    ok(rc.apply_rename(root, rows2) == 6, "doi ten 6 file")
    ok(sorted(p.name for p in root.iterdir() if p.name.startswith("Anh_")) == ["Anh_0001.CR2", "Anh_0002.CR2", "Anh_0002.xmp", "Anh_0003.JPG", "Anh_0003.NEF", "Anh_0004.JPG"], "ten moi dung")
    ok(rc.undo_rename(root) == 6 and sorted(p.name for p in root.iterdir() if p.name != rc.LOG) == before, "hoan tac tra lai ten cu")
    ok(rc.undo_rename(root) == 0, "het nhat ky thi bao chua co gi")

# 4) thu muc con + zip
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / "shoot2"
    (root / "An").mkdir(parents=True); (root / "Binh").mkdir()
    (root / "An" / "IMG_0001.CR2").write_bytes(A("2024:06:01 10:00:00")); (root / "An" / "IMG_0001.JPG").write_bytes(A("2024:06:01 10:00:00"))
    (root / "Binh" / "IMG_0001.NEF").write_bytes(B("2024:06:01 10:00:05")); (root / "Binh" / "IMG_0001.JPG").write_bytes(B("2024:06:01 10:00:05"))
    files, infos = rc.scan_folder(root, recursive=True)
    items = rc.group_items(files, infos, root, True)
    rows, _ = rc.make_plan(items, "Anh", "1")
    ok(len(files) == 4 and len(items) == 2 and {r["cam"] for r in rows} == {"Canon EOS R5 #1111 · An", "NIKON Z 8 #2222 · Binh"}, "thu muc con: 4 file, 2 anh, nhan may kem ten thu muc")
    rc.apply_rename(root, rows)
    names = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and p.name != rc.LOG)
    ok(names == ["An/Anh_0001.CR2", "An/Anh_0001.JPG", "Binh/Anh_0002.JPG", "Binh/Anh_0002.NEF"], "doi ten tai cho trong tung thu muc con, so thu tu chung")
    entries = [(root / n, n, None) for n in names]
    seen = []
    rc.write_zip(Path(tmp) / "out.zip", entries, lambda a, b: seen.append((a, b)))
    zf = zipfile.ZipFile(Path(tmp) / "out.zip")
    ok(zf.testzip() is None and sorted(zf.namelist()) == names and seen[-1][0] == seen[-1][1], "zip hop le, du file, tien do toi 100%")
    ok(all(hashlib.md5(zf.read(n)).hexdigest() == hashlib.md5((root / n).read_bytes()).hexdigest() for n in names), "noi dung zip dung")
    zf.close()
    try:
        rc.write_zip(Path(tmp) / "cancel.zip", entries, cancel=lambda: True)
    except rc.Cancelled:
        ok(not (Path(tmp) / "cancel.zip").exists(), "dung giua chung thi xoa zip do")

print("\nTHAT BAI: %d" % fails if fails else "\nTAT CA DAT")
sys.exit(1 if fails else 0)

# -*- coding: utf-8 -*-
"""Lõi xử lý (không có giao diện): đọc giờ chụp + máy ảnh, ghép file, sắp xếp, đổi tên, hoàn tác, nén zip.
Cùng logic với core.js của trang web."""
import json, re, shutil, struct, subprocess, uuid, zipfile
from datetime import datetime, timedelta
from pathlib import Path

RAW = {".cr2", ".cr3", ".crw", ".nef", ".nrw", ".arw", ".srf", ".sr2", ".dng",
       ".raf", ".orf", ".rw2", ".pef", ".srw", ".3fr", ".iiq", ".rwl", ".x3f",
       ".fff", ".mrw", ".erf", ".kdc", ".dcr", ".mef", ".mos", ".gpr", ".raw"}
SIDE = {".jpg", ".jpeg", ".xmp", ".heic", ".hif"}
LOG = "_nhat_ky_doi_ten.json"
OFFSETS = "_do_lech_gio.json"
HEAD = 4 * 1024 * 1024
PAIR_TOL = timedelta(seconds=2)  # JPG và RAW cùng một lần bấm máy lệch nhau tối đa 2 giây
NO_CAM = "Không rõ máy"
EXIFTOOL = shutil.which("exiftool") or next((p for p in
    ("/usr/local/bin/exiftool", "/opt/homebrew/bin/exiftool") if Path(p).exists()), None)


def is_raw(name): return Path(name).suffix.lower() in RAW
def is_xmp(name): return Path(name).suffix.lower() == ".xmp"
def is_wanted(name): return Path(name).suffix.lower() in RAW | SIDE
def has_exif(name): return is_wanted(name) and not is_xmp(name)


# ---------------------------------------------------------------- đọc EXIF
def read_tags(d, base):
    """Đọc các thẻ cần thiết từ một khối TIFF/EXIF: giờ chụp (0x9003), lẻ giây (0x9291), hãng/dòng máy (0x010F/0x0110), số seri (0xA431)."""
    e = "<" if d[base:base + 2] == b"II" else ">"
    u = lambda f, o: struct.unpack_from(e + f, d, o)[0]

    def ascii_at(s, n, strict):
        raw = d[s:s + n].split(b"\0")[0]
        return (raw.decode("ascii") if strict else raw.decode("ascii", "replace")).strip()

    tags, todo, k = {}, [u("I", base + 4)], 0
    while k < len(todo):
        p = base + todo[k]
        for i in range(u("H", p)):
            q = p + 2 + i * 12
            tag, n = u("H", q), u("I", q + 4)
            at = q + 8 if n <= 4 else base + u("I", q + 8)
            if tag == 0x8769 and len(todo) == 1:
                todo.append(u("I", q + 8))
            elif tag in (0x9003, 0x9291, 0x010F, 0x0110, 0xA431):
                try:
                    tags.setdefault(tag, ascii_at(at, n, tag in (0x9003, 0x9291)))
                except Exception:
                    pass  # thẻ hỏng: bỏ qua thẻ này, không bỏ cả khối
        k += 1
    return tags


def cam_name(tags):
    make, model = tags.get(0x010F, ""), tags.get(0x0110, "")
    first = make.split()[0].lower() if make.split() else ""
    name = model if first and model.lower().startswith(first) else (make + " " + model).strip()
    serial = tags.get(0xA431, "").lstrip("0")
    return (name + (" #" + serial if serial else ""))[:90]


def block_time(tags):
    """Giờ chụp từ tags của một khối, hoặc None nếu khối không có/hỏng."""
    try:
        t = datetime.strptime(tags[0x9003], "%Y:%m:%d %H:%M:%S")
    except (KeyError, ValueError):
        return None
    sub = tags.get(0x9291, "")
    return t.replace(microsecond=int(sub[:6].ljust(6, "0"))) if sub.isdigit() else t


def capture_info(data, fallback_ts):
    """data: tối đa 4 MB đầu của file. Trả về (thời gian, nguồn, tên máy).
    Khối đầu tiên có giờ hợp lệ thắng. Tên máy lấy từ khối đầu tiên có hãng/dòng máy: file CR3 của Canon để
    hãng/dòng máy (CMT1) và giờ chụp (CMT2) ở hai khối TIFF khác nhau."""
    t, cam = None, ""
    for m in re.finditer(rb"II\*\0|MM\0\*|IIRO|IIRS|IIU\0", data):
        try:
            tags = read_tags(data, m.start())
        except Exception:
            continue
        if t is None:
            t = block_time(tags)
        if not cam:
            cam = cam_name(tags)
        if t is not None and cam:
            break
    if t is not None:
        return t, "EXIF", cam
    m = re.search(rb"(?:19|20)\d\d:\d\d:\d\d \d\d:\d\d:\d\d", data)
    if m:
        try:
            return datetime.strptime(m.group().decode(), "%Y:%m:%d %H:%M:%S"), "EXIF", cam
        except ValueError:
            pass
    return datetime.fromtimestamp(fallback_ts), "Ngày sửa file", cam


def exiftool_infos(paths):
    """Dự phòng cho máy ảnh lạ: nhờ ExifTool (nếu đã cài) đọc giờ + tên máy."""
    out = {}
    if not EXIFTOOL or not paths:
        return out
    try:
        r = subprocess.run([EXIFTOOL, "-json", "-charset", "filename=utf8", "-DateTimeOriginal", "-CreateDate",
                            "-SubSecTimeOriginal", "-Make", "-Model", "-SerialNumber", *map(str, paths)],
                           capture_output=True, text=True, encoding="utf-8")
        for x in json.loads(r.stdout or "[]"):
            try:
                t = datetime.strptime(str(x.get("DateTimeOriginal") or x.get("CreateDate"))[:19], "%Y:%m:%d %H:%M:%S")
                sub = str(x.get("SubSecTimeOriginal", ""))
                if sub.isdigit():
                    t = t.replace(microsecond=int(sub[:6].ljust(6, "0")))
                make, model = str(x.get("Make", "")), str(x.get("Model", ""))
                first = make.split()[0].lower() if make.split() else ""
                cam = model if first and model.lower().startswith(first) else (make + " " + model).strip()
                if x.get("SerialNumber"):
                    cam += " #" + str(x["SerialNumber"]).lstrip("0")
                out[str(Path(x["SourceFile"]))] = (t, "ExifTool", cam[:90])
            except ValueError:
                pass
    except (OSError, ValueError):
        pass
    return out


# ---------------------------------------------------------------- quét thư mục
def scan_folder(root, recursive=False, progress=None, cancel=None):
    """Trả về (files, infos). infos[path] = (thời gian, nguồn, tên máy) cho mọi file có EXIF."""
    root = Path(root)
    found = []
    it = root.rglob("*") if recursive else root.iterdir()
    for p in it:
        rel = p.relative_to(root).parts
        if any(x.startswith(".") or x.startswith("__tmp_") for x in rel):
            continue
        if p.is_file() and is_wanted(p.name):
            found.append(p)
    files = sorted(found, key=lambda p: str(p.relative_to(root)).lower())
    infos, todo = {}, [p for p in files if has_exif(p.name)]
    for i, p in enumerate(todo):
        if cancel and cancel():
            raise InterruptedError("Đã dừng")
        try:
            with open(p, "rb") as f:
                head = f.read(HEAD)
            infos[p] = capture_info(head, p.stat().st_mtime)
        except OSError:
            infos[p] = (datetime.fromtimestamp(0), "Ngày sửa file", "")
        if progress:
            progress(i + 1, len(todo))
    weak = [p for p in todo if infos[p][1] != "EXIF"]
    for k, v in exiftool_infos(weak).items():
        for p in weak:
            if str(p) == k:
                infos[p] = v
    return files, infos


# ---------------------------------------------------------------- ghép & sắp xếp
def cam_label(p, info, root, recursive):
    label = info[2] or NO_CAM
    if recursive and p.parent != root:
        label += " · " + str(p.parent.relative_to(root))
    return label


def group_items(files, infos, root, recursive=False):
    """Mỗi file RAW là một ảnh. File kèm có EXIF (jpg/heic/hif) đi theo RAW cùng tên nếu giờ chụp khớp (≤2 giây);
    không khớp thì thành ảnh riêng. .xmp đi theo RAW cùng tên (cùng thư mục)."""
    root = Path(root)
    items, by_stem = [], {}

    def make(p, has_raw):
        t, src, cam = infos.get(p, (datetime.fromtimestamp(0), "?", ""))
        it = {"t": t, "src": src, "cam": cam_label(p, (t, src, cam), root, recursive), "has_raw": has_raw, "files": [p]}
        items.append(it)
        by_stem.setdefault((p.parent, p.stem.lower()), []).append(it)

    for p in files:
        if is_raw(p.name):
            make(p, True)
    for p in files:
        if is_raw(p.name) or is_xmp(p.name):
            continue
        ext = p.suffix.lower()
        t, src, _ = infos.get(p, (datetime.fromtimestamp(0), "?", ""))
        cands = [it for it in by_stem.get((p.parent, p.stem.lower()), [])
                 if it["has_raw"] and not any(f.suffix.lower() == ext for f in it["files"])]
        best = None
        for it in cands:
            if src == "EXIF" and it["src"] == "EXIF":
                d = abs(it["t"] - t)
                if d <= PAIR_TOL and (best is None or d < abs(best["t"] - t)):
                    best = it
            elif best is None:
                best = it  # không có giờ EXIF để so: ghép theo tên như bản cũ
        if best:
            best["files"].append(p)
        else:
            make(p, False)
    for p in files:
        if is_xmp(p.name):
            c = by_stem.get((p.parent, p.stem.lower()))
            if c:
                c[0]["files"].append(p)  # không có ảnh nào cùng tên: để nguyên
    return items


def parse_offset(text):
    """'+2:10' (phút:giây), '-1:00:00' (giờ:phút:giây), '+130' (giây). Trống = 0. Sai định dạng -> None."""
    s = re.sub(r"\s+", "", str(text or ""))
    if not s:
        return 0
    m = re.fullmatch(r"([+-])?(\d+)(?::(\d{1,2}))?(?::(\d{1,2}))?", s)
    if not m:
        return None
    sign = -1 if m.group(1) == "-" else 1
    a = int(m.group(2))
    b = None if m.group(3) is None else int(m.group(3))
    c = None if m.group(4) is None else int(m.group(4))
    if (b is not None and b > 59) or (c is not None and c > 59):
        return None
    if b is None:
        return sign * a
    return sign * (a * 60 + b if c is None else a * 3600 + b * 60 + c)


def fmt_offset(sec):
    if not sec:
        return ""
    s = abs(int(sec))
    h, m, r = s // 3600, s % 3600 // 60, s % 60
    return ("-" if sec < 0 else "+") + (f"{h}:{m:02d}:{r:02d}" if h else f"{m}:{r:02d}")


def make_plan(items, name, start, time_only=False, offsets=None):
    """Trả về (rows, lỗi). rows: [{path, new_path, t, src, cam}]."""
    name = (name or "").strip()
    start = str(start).strip()
    if not name or re.search(r'[\\/:*?"<>|]', name) or not start.isdigit():
        return [], "Tên hoặc số bắt đầu không hợp lệ"
    s = int(start)
    if s + len(items) - 1 > 9999:
        return [], "Vượt quá 9999, hãy giảm số bắt đầu hoặc chia thư mục"
    offsets = offsets or {}
    adj = lambda it: it["t"] + timedelta(seconds=offsets.get(it["cam"], 0))
    key = lambda it: ((adj(it).time() if time_only else adj(it)), it["files"][0].name.lower())
    rows = []
    for n, it in enumerate(sorted(items, key=key), s):
        for p in it["files"]:
            rows.append({"path": p, "new_path": p.with_name(f"{name}_{n:04d}{p.suffix}"),
                         "t": adj(it), "src": it["src"], "cam": it["cam"]})
    return rows, None


# ---------------------------------------------------------------- đổi tên an toàn + nhật ký
def safe_rename(pairs):
    """Đổi tên 2 bước để không đè file; lỗi thì trả lại tên cũ."""
    done = []
    try:
        temps = []
        for old, new in pairs:
            tmp = old.with_name(f"__tmp_{uuid.uuid4().hex}{old.suffix}")
            old.rename(tmp); done.append((old, tmp))
            temps.append((tmp, new))
        for tmp, new in temps:
            if new.exists():
                raise FileExistsError(f"Đã có file {new.name}")
            tmp.rename(new); done.append((tmp, new))
    except Exception:
        for a, b in reversed(done):
            b.rename(a)
        raise


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text("utf-8"))
    except (OSError, ValueError):
        return default


def apply_rename(root, rows):
    """Ghi nhật ký rồi đổi tên. Trả về số file đã đổi."""
    root = Path(root)
    changes = [(r["path"], r["new_path"]) for r in rows if r["path"] != r["new_path"]]
    if not changes:
        return 0
    log = root / LOG
    old_text = log.read_text("utf-8") if log.exists() else None
    history = read_json(log, [])
    history.append([[o.relative_to(root).as_posix(), n.relative_to(root).as_posix()] for o, n in changes])
    log.write_text(json.dumps(history, ensure_ascii=False), "utf-8")
    try:
        safe_rename(changes)
    except Exception:
        if old_text is None:
            log.unlink(missing_ok=True)
        else:
            log.write_text(old_text, "utf-8")
        raise
    return len(changes)


def undo_rename(root):
    """Trả lại tên cũ cho lần đổi gần nhất. Trả về số file, hoặc 0 nếu chưa có gì."""
    root = Path(root)
    log = root / LOG
    history = read_json(log, [])
    if not history:
        return 0
    last = history.pop()
    safe_rename([(root / n, root / o) for o, n in last])
    log.write_text(json.dumps(history, ensure_ascii=False), "utf-8")
    return len(last)


# ---------------------------------------------------------------- nén zip (không nén, có zip64)
class Cancelled(Exception):
    pass


def write_zip(dest, entries, progress=None, cancel=None):
    """entries: [(Path, tên trong zip, datetime hoặc None)]. RAW không nén được nên chỉ lưu (STORED), rất nhanh."""
    dest = Path(dest)
    total = sum(p.stat().st_size for p, _, _ in entries)
    done = 0
    try:
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_STORED, allowZip64=True) as zf:
            for p, arc, t in entries:
                zi = zipfile.ZipInfo.from_file(p, arc)
                zi.compress_type = zipfile.ZIP_STORED
                if t and t.year >= 1980:
                    zi.date_time = (t.year, t.month, t.day, t.hour, t.minute, t.second)
                with open(p, "rb") as src, zf.open(zi, "w", force_zip64=zi.file_size >= 0x7FFFFFFF) as out:
                    while True:
                        if cancel and cancel():
                            raise Cancelled()
                        buf = src.read(1024 * 1024)
                        if not buf:
                            break
                        out.write(buf)
                        done += len(buf)
                        if progress:
                            progress(done, total)
    except BaseException:
        dest.unlink(missing_ok=True)
        raise

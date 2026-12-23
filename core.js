// Phần xử lý thuần (không đụng tới Drive): đọc giờ chụp RAW, sắp xếp, đặt tên mới.
// Port từ sap_xep_raw_mac.py. Thời gian lưu dạng "micro-giây từ 1970, coi như UTC" (giờ ghi trên máy ảnh, không đổi múi giờ).
(function (root) {
  "use strict";

  const RAW = new Set([".cr2", ".cr3", ".crw", ".nef", ".nrw", ".arw", ".srf", ".sr2", ".dng",
    ".raf", ".orf", ".rw2", ".pef", ".srw", ".3fr", ".iiq", ".rwl", ".x3f",
    ".fff", ".mrw", ".erf", ".kdc", ".dcr", ".mef", ".mos", ".gpr", ".raw"]);
  const SIDE = new Set([".jpg", ".jpeg", ".xmp", ".heic", ".hif"]);
  const LOG = "_nhat_ky_doi_ten.json";
  const HEAD_BYTES = 4 * 1024 * 1024;
  const US_PER_DAY = 86400 * 1e6;

  function extOf(name) {
    const i = name.lastIndexOf(".");
    return i > 0 ? name.slice(i) : "";
  }
  function stemOf(name) {
    const e = extOf(name);
    return e ? name.slice(0, -e.length) : name;
  }
  const isRaw = (name) => RAW.has(extOf(name).toLowerCase());
  const isWanted = (name) => {
    const e = extOf(name).toLowerCase();
    return RAW.has(e) || SIDE.has(e);
  };

  // "YYYY:MM:DD HH:MM:SS" -> ms (UTC). Ném lỗi nếu không hợp lệ (giống strptime).
  function parseDT(s) {
    const m = /^(\d{4}):(\d{2}):(\d{2}) (\d{2}):(\d{2}):(\d{2})$/.exec(s || "");
    if (!m) throw new Error("bad datetime");
    const [Y, Mo, D, h, mi, se] = m.slice(1).map(Number);
    if (Y < 1000 || Mo < 1 || Mo > 12 || D < 1 || h > 23 || mi > 59 || se > 59) throw new Error("bad datetime");
    const ms = Date.UTC(Y, Mo - 1, D, h, mi, se);
    if (new Date(ms).getUTCDate() !== D) throw new Error("bad day");
    return ms;
  }

  // Đọc DateTimeOriginal (+ phần lẻ giây) từ một khối TIFF/EXIF bắt đầu tại `base`.
  function tiffTime(d, base) {
    const dv = new DataView(d.buffer, d.byteOffset, d.byteLength);
    const le = d[base] === 0x49 && d[base + 1] === 0x49; // "II"
    const u16 = (o) => dv.getUint16(o, le);
    const u32 = (o) => dv.getUint32(o, le);
    const tags = {};
    const todo = [u32(base + 4)];
    for (let k = 0; k < todo.length; k++) {
      const p = base + todo[k];
      const cnt = u16(p);
      for (let i = 0; i < cnt; i++) {
        const q = p + 2 + i * 12;
        const tag = u16(q), n = u32(q + 4);
        if (tag === 0x8769 && todo.length === 1) {
          todo.push(u32(q + 8));
        } else if (tag === 0x9003 || tag === 0x9291) {
          const s = n <= 4 ? q + 8 : base + u32(q + 8);
          let str = "";
          for (let j = s; j < Math.min(s + n, d.length) && d[j] !== 0; j++) {
            if (d[j] > 127) throw new Error("non-ascii");
            str += String.fromCharCode(d[j]);
          }
          tags[tag] = str.trim();
        }
      }
    }
    const ms = parseDT(tags[0x9003]);
    const sub = tags[0x9291] || "";
    const micro = /^\d+$/.test(sub) ? parseInt(sub.slice(0, 6).padEnd(6, "0"), 10) : 0;
    return ms * 1000 + micro;
  }

  // d: Uint8Array (tối đa 4 MB đầu của file). fallbackMs: ngày sửa file (ms, giờ thật).
  // Trả về { us, src } với src = "EXIF" | "Ngày sửa file".
  function captureTime(d, fallbackMs) {
    for (let i = 0; i + 4 <= d.length; i++) {
      const a = d[i], b = d[i + 1], c = d[i + 2], e = d[i + 3];
      const hit =
        (a === 0x49 && b === 0x49 && c === 0x2a && e === 0) ||    // II*\0
        (a === 0x4d && b === 0x4d && c === 0 && e === 0x2a) ||    // MM\0*
        (a === 0x49 && b === 0x49 && c === 0x52 && e === 0x4f) || // IIRO
        (a === 0x49 && b === 0x49 && c === 0x52 && e === 0x53) || // IIRS
        (a === 0x49 && b === 0x49 && c === 0x55 && e === 0);      // IIU\0
      if (hit) {
        try { return { us: tiffTime(d, i), src: "EXIF" }; } catch (_) { /* thử khối kế tiếp */ }
      }
    }
    let text = "";
    for (let i = 0; i < d.length; i += 65536) {
      text += String.fromCharCode.apply(null, d.subarray(i, Math.min(i + 65536, d.length)));
    }
    const m = /(?:19|20)\d\d:\d\d:\d\d \d\d:\d\d:\d\d/.exec(text);
    if (m) {
      try { return { us: parseDT(m[0]) * 1000, src: "EXIF" }; } catch (_) { /* rơi xuống ngày sửa */ }
    }
    return mtimeTime(fallbackMs);
  }

  function mtimeTime(ms) {
    const t = new Date(ms); // đổi sang giờ địa phương rồi coi như "giờ máy ảnh"
    const us = Date.UTC(t.getFullYear(), t.getMonth(), t.getDate(), t.getHours(), t.getMinutes(), t.getSeconds()) * 1000
      + t.getMilliseconds() * 1000;
    return { us, src: "Ngày sửa file" };
  }

  // files: [{id, name, ...}], times: Map id -> {us, src}
  // Gom theo tên gốc (không phân biệt hoa/thường): mỗi file RAW là một ảnh; file kèm đi theo RAW đầu tiên.
  function groupItems(files, times) {
    const cmp = (a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0);
    const groups = new Map();
    for (const f of files.filter((x) => isWanted(x.name)).sort(cmp)) {
      const k = stemOf(f.name).toLowerCase();
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k).push(f);
    }
    const items = [];
    for (const g of groups.values()) {
      const raws = g.filter((f) => isRaw(f.name));
      const side = g.filter((f) => !isRaw(f.name));
      raws.forEach((raw, i) => {
        const t = times.get(raw.id) || { us: 0, src: "?" };
        items.push({ us: t.us, src: t.src, files: [raw].concat(i === 0 ? side : []) });
      });
    }
    return items;
  }

  // Trả về { error } hoặc { rows: [{id, old, new, us, src}], count }
  function makePlan(items, { name, start, timeOnly }) {
    name = (name || "").trim();
    start = String(start == null ? "" : start);
    if (!name || /[\\/:*?"<>|]/.test(name) || !/^\d+$/.test(start)) {
      return { error: "Tên hoặc số bắt đầu không hợp lệ" };
    }
    const s = parseInt(start, 10);
    if (s + items.length - 1 > 9999) {
      return { error: "Vượt quá 9999, hãy giảm số bắt đầu hoặc chia thư mục" };
    }
    const key = (it) => (timeOnly ? ((it.us % US_PER_DAY) + US_PER_DAY) % US_PER_DAY : it.us);
    const low = (it) => it.files[0].name.toLowerCase();
    const sorted = items.slice().sort((a, b) => (key(a) - key(b)) || (low(a) < low(b) ? -1 : low(a) > low(b) ? 1 : 0));
    const rows = [];
    sorted.forEach((it, i) => {
      const n = s + i;
      for (const f of it.files) {
        rows.push({ id: f.id, old: f.name, new: `${name}_${String(n).padStart(4, "0")}${extOf(f.name)}`, us: it.us, src: it.src });
      }
    });
    return { rows, count: items.length };
  }

  function fmtTime(us) {
    const t = new Date(Math.floor(us / 1000));
    const p = (x) => String(x).padStart(2, "0");
    return `${p(t.getUTCDate())}/${p(t.getUTCMonth() + 1)}/${t.getUTCFullYear()} ${p(t.getUTCHours())}:${p(t.getUTCMinutes())}:${p(t.getUTCSeconds())}`;
  }

  const api = { RAW, SIDE, LOG, HEAD_BYTES, extOf, stemOf, isRaw, isWanted, captureTime, mtimeTime, groupItems, makePlan, fmtTime };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.RawCore = api;
})(typeof window !== "undefined" ? window : globalThis);

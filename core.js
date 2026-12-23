// Phần xử lý thuần (không đụng tới Drive): đọc giờ chụp + máy ảnh, ghép file, sắp xếp, đặt tên, ghi zip.
// Port từ sap_xep_raw_mac.py. Thời gian lưu dạng "micro-giây từ 1970, coi như UTC" (giờ ghi trên máy ảnh, không đổi múi giờ).
(function (root) {
  "use strict";

  const RAW = new Set([".cr2", ".cr3", ".crw", ".nef", ".nrw", ".arw", ".srf", ".sr2", ".dng",
    ".raf", ".orf", ".rw2", ".pef", ".srw", ".3fr", ".iiq", ".rwl", ".x3f",
    ".fff", ".mrw", ".erf", ".kdc", ".dcr", ".mef", ".mos", ".gpr", ".raw"]);
  const SIDE = new Set([".jpg", ".jpeg", ".xmp", ".heic", ".hif"]);
  const LOG = "_nhat_ky_doi_ten.json";
  const OFFSETS = "_do_lech_gio.json";
  const HEAD_BYTES = 4 * 1024 * 1024;
  const US_PER_DAY = 86400 * 1e6;
  const PAIR_TOL_US = 2 * 1e6; // JPG và RAW cùng một lần bấm máy lệch nhau tối đa 2 giây

  function extOf(name) {
    const i = name.lastIndexOf(".");
    return i > 0 ? name.slice(i) : "";
  }
  function stemOf(name) {
    const e = extOf(name);
    return e ? name.slice(0, -e.length) : name;
  }
  const isRaw = (name) => RAW.has(extOf(name).toLowerCase());
  const isXmp = (name) => extOf(name).toLowerCase() === ".xmp";
  const isWanted = (name) => {
    const e = extOf(name).toLowerCase();
    return RAW.has(e) || SIDE.has(e);
  };
  // file có thể chứa EXIF để đọc giờ (mọi thứ trừ .xmp)
  const hasExif = (name) => isWanted(name) && !isXmp(name);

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

  // Đọc các thẻ cần thiết từ một khối TIFF/EXIF bắt đầu tại `base`:
  // giờ chụp (0x9003), lẻ giây (0x9291), hãng/dòng máy (0x010F/0x0110), số seri (0xA431).
  function readTags(d, base) {
    const dv = new DataView(d.buffer, d.byteOffset, d.byteLength);
    const le = d[base] === 0x49 && d[base + 1] === 0x49; // "II"
    const u16 = (o) => dv.getUint16(o, le);
    const u32 = (o) => dv.getUint32(o, le);
    const tags = {};
    const todo = [u32(base + 4)];
    const ascii = (s, n, strict) => {
      let str = "";
      for (let j = s; j < Math.min(s + n, d.length) && d[j] !== 0; j++) {
        if (d[j] > 127) { if (strict) throw new Error("non-ascii"); str += "?"; } else str += String.fromCharCode(d[j]);
      }
      return str.trim();
    };
    for (let k = 0; k < todo.length; k++) {
      const p = base + todo[k];
      const cnt = u16(p);
      for (let i = 0; i < cnt; i++) {
        const q = p + 2 + i * 12;
        const tag = u16(q), n = u32(q + 4);
        if (tag === 0x8769 && todo.length === 1) {
          todo.push(u32(q + 8));
        } else if (tag === 0x9003 || tag === 0x9291 || tag === 0x010f || tag === 0x0110 || tag === 0xa431) {
          if (tags[tag] !== undefined) continue;
          try { tags[tag] = ascii(n <= 4 ? q + 8 : base + u32(q + 8), n, tag === 0x9003 || tag === 0x9291); } catch (_) { /* thẻ hỏng: bỏ thẻ này, không bỏ cả khối */ }
        }
      }
    }
    return tags;
  }
  function camName(tags) {
    const make = (tags[0x010f] || "").trim(), model = (tags[0x0110] || "").trim();
    // nhiều hãng ghi tên hãng lặp trong dòng máy ("Canon Canon EOS R5", "NIKON CORPORATION" + "NIKON Z 8"), bỏ phần lặp
    const firstWord = make.split(/\s+/)[0].toLowerCase();
    const name = firstWord && model.toLowerCase().startsWith(firstWord) ? model : (make + " " + model).trim();
    const serial = (tags[0xa431] || "").replace(/^0+/, "");
    return (name + (serial ? " #" + serial : "")).slice(0, 90);
  }
  function blockTime(tags) { // us, hoặc null nếu khối không có/hỏng giờ chụp
    try {
      const ms = parseDT(tags[0x9003]);
      const sub = tags[0x9291] || "";
      return ms * 1000 + (/^\d+$/.test(sub) ? parseInt(sub.slice(0, 6).padEnd(6, "0"), 10) : 0);
    } catch (_) { return null; }
  }

  // d: Uint8Array (tối đa 4 MB đầu của file). fallbackMs: ngày sửa file (ms, giờ thật).
  // Trả về { us, src, cam } với src = "EXIF" | "Ngày sửa file".
  // Khối đầu tiên có giờ hợp lệ thắng. Tên máy lấy từ khối đầu tiên có hãng/dòng máy: file CR3 của Canon
  // để hãng/dòng máy và giờ chụp ở hai khối TIFF khác nhau.
  function captureTime(d, fallbackMs) {
    let us = null, cam = "";
    for (let i = 0; i + 4 <= d.length; i++) {
      const a = d[i], b = d[i + 1], c = d[i + 2], e = d[i + 3];
      const hit =
        (a === 0x49 && b === 0x49 && c === 0x2a && e === 0) ||    // II*\0
        (a === 0x4d && b === 0x4d && c === 0 && e === 0x2a) ||    // MM\0*
        (a === 0x49 && b === 0x49 && c === 0x52 && e === 0x4f) || // IIRO
        (a === 0x49 && b === 0x49 && c === 0x52 && e === 0x53) || // IIRS
        (a === 0x49 && b === 0x49 && c === 0x55 && e === 0);      // IIU\0
      if (!hit) continue;
      let tags;
      try { tags = readTags(d, i); } catch (_) { continue; }
      if (us === null) us = blockTime(tags);
      if (!cam) cam = camName(tags);
      if (us !== null && cam) break;
    }
    if (us !== null) return { us, src: "EXIF", cam };
    let text = "";
    for (let i = 0; i < d.length; i += 65536) {
      text += String.fromCharCode.apply(null, d.subarray(i, Math.min(i + 65536, d.length)));
    }
    const m = /(?:19|20)\d\d:\d\d:\d\d \d\d:\d\d:\d\d/.exec(text);
    if (m) {
      try { return { us: parseDT(m[0]) * 1000, src: "EXIF", cam }; } catch (_) { /* rơi xuống ngày sửa */ }
    }
    const f = mtimeTime(fallbackMs);
    f.cam = cam;
    return f;
  }

  function mtimeTime(ms) {
    const t = new Date(ms); // đổi sang giờ địa phương rồi coi như "giờ máy ảnh"
    const us = Date.UTC(t.getFullYear(), t.getMonth(), t.getDate(), t.getHours(), t.getMinutes(), t.getSeconds()) * 1000
      + t.getMilliseconds() * 1000;
    return { us, src: "Ngày sửa file", cam: "" };
  }

  const camLabel = (f, t) => [(t && t.cam) || "Không rõ máy", f.uploader].filter(Boolean).join(" · ");

  // files: [{id, name, uploader?}], times: Map id -> {us, src, cam}
  // Mỗi file RAW là một ảnh. File kèm có EXIF (jpg/heic/hif) đi theo RAW cùng tên nếu giờ chụp khớp (≤2 giây),
  // không khớp (máy khác trùng tên IMG_0001) thì tự thành một ảnh riêng. .xmp đi theo RAW cùng tên.
  function groupItems(files, times) {
    const cmp = (a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0);
    const wanted = files.filter((x) => isWanted(x.name)).sort(cmp);
    const T = (f) => times.get(f.id) || { us: 0, src: "?", cam: "" };
    const byStem = new Map(), items = [];
    const make = (f, hasRaw) => {
      const t = T(f);
      const it = { us: t.us, src: t.src, cam: camLabel(f, t), hasRaw, files: [f] };
      items.push(it);
      const k = stemOf(f.name).toLowerCase();
      if (!byStem.has(k)) byStem.set(k, []);
      byStem.get(k).push(it);
    };
    for (const f of wanted) if (isRaw(f.name)) make(f, true);
    for (const f of wanted) {
      if (isRaw(f.name) || isXmp(f.name)) continue;
      const t = T(f), ext = extOf(f.name).toLowerCase();
      const cands = (byStem.get(stemOf(f.name).toLowerCase()) || []).filter((it) => it.hasRaw && !it.files.some((x) => extOf(x.name).toLowerCase() === ext));
      let best = null;
      for (const it of cands) {
        if (t.src === "EXIF" && it.src === "EXIF") {
          const diff = Math.abs(it.us - t.us);
          if (diff <= PAIR_TOL_US && (!best || diff < Math.abs(best.us - t.us))) best = it;
        } else if (!best) best = it; // không có giờ EXIF để so: ghép theo tên như bản Python
      }
      if (best) best.files.push(f); else make(f, false);
    }
    for (const f of wanted) {
      if (!isXmp(f.name)) continue;
      const c = byStem.get(stemOf(f.name).toLowerCase());
      if (c && c.length) c[0].files.push(f); // không có ảnh nào cùng tên: để nguyên, không đổi tên
    }
    return items;
  }

  // "+2:10" (phút:giây), "-1:00:00" (giờ:phút:giây), "+130" (giây). Trống = 0. Sai định dạng = NaN.
  function parseOffset(str) {
    str = String(str || "").trim().replace(/\s+/g, "");
    if (!str) return 0;
    const m = /^([+-])?(\d+)(?::(\d{1,2}))?(?::(\d{1,2}))?$/.exec(str);
    if (!m) return NaN;
    const sign = m[1] === "-" ? -1 : 1;
    const a = Number(m[2]), b = m[3] == null ? null : Number(m[3]), c = m[4] == null ? null : Number(m[4]);
    if ((b != null && b > 59) || (c != null && c > 59)) return NaN;
    if (b == null) return sign * a;
    return sign * (c == null ? a * 60 + b : a * 3600 + b * 60 + c);
  }
  function fmtOffset(sec) {
    if (!sec) return "";
    const s = Math.abs(sec), p = (x) => String(x).padStart(2, "0");
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
    return (sec < 0 ? "-" : "+") + (h ? `${h}:${p(m)}:${p(r)}` : `${m}:${p(r)}`);
  }

  // offsets: { [camLabel]: giây cộng vào giờ của máy đó }
  // Trả về { error } hoặc { rows: [{id, old, new, us, src, cam}], count }
  function makePlan(items, { name, start, timeOnly, offsets }) {
    name = (name || "").trim();
    start = String(start == null ? "" : start);
    if (!name || /[\\/:*?"<>|]/.test(name) || !/^\d+$/.test(start)) {
      return { error: "Tên hoặc số bắt đầu không hợp lệ" };
    }
    const s = parseInt(start, 10);
    if (s + items.length - 1 > 9999) {
      return { error: "Vượt quá 9999, hãy giảm số bắt đầu hoặc chia thư mục" };
    }
    offsets = offsets || {};
    const adj = (it) => it.us + (Number(offsets[it.cam]) || 0) * 1e6;
    const key = (it) => (timeOnly ? ((adj(it) % US_PER_DAY) + US_PER_DAY) % US_PER_DAY : adj(it));
    const low = (it) => it.files[0].name.toLowerCase();
    const sorted = items.slice().sort((a, b) => (key(a) - key(b)) || (low(a) < low(b) ? -1 : low(a) > low(b) ? 1 : 0));
    const rows = [];
    sorted.forEach((it, i) => {
      const n = s + i;
      for (const f of it.files) {
        rows.push({ id: f.id, old: f.name, new: `${name}_${String(n).padStart(4, "0")}${extOf(f.name)}`, us: adj(it), src: it.src, cam: it.cam });
      }
    });
    return { rows, count: items.length };
  }

  function fmtTime(us) {
    const t = new Date(Math.floor(us / 1000));
    const p = (x) => String(x).padStart(2, "0");
    return `${p(t.getUTCDate())}/${p(t.getUTCMonth() + 1)}/${t.getUTCFullYear()} ${p(t.getUTCHours())}:${p(t.getUTCMinutes())}:${p(t.getUTCSeconds())}`;
  }

  /* ---------------- ZIP streaming (không nén, có zip64) ---------------- */
  const CRC_TABLE = (() => {
    const t = new Uint32Array(256);
    for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; }
    return t;
  })();
  function crc32(buf, crc = 0) {
    let c = ~crc >>> 0;
    for (let i = 0; i < buf.length; i++) c = CRC_TABLE[(c ^ buf[i]) & 0xff] ^ (c >>> 8);
    return ~c >>> 0;
  }
  // us (giờ ảnh, coi như UTC) -> {date, time} theo định dạng MS-DOS (tối thiểu 1980)
  function dosDateTime(us) {
    const t = new Date(Math.floor(us / 1000));
    const y = Math.max(1980, t.getUTCFullYear());
    return {
      date: ((y - 1980) << 9) | ((t.getUTCMonth() + 1) << 5) | t.getUTCDate(),
      time: (t.getUTCHours() << 11) | (t.getUTCMinutes() << 5) | (t.getUTCSeconds() >> 1)
    };
  }

  // write: async (Uint8Array) => void. z64At chỉ để kiểm thử (mặc định 4 GiB - 1).
  class ZipWriter {
    constructor(write, opts = {}) { this.write = write; this.pos = 0; this.entries = []; this.z64At = opts.zip64At != null ? opts.zip64At : 0xffffffff; }
    async put(u8) { await this.write(u8); this.pos += u8.length; }
    // size: số byte chắc chắn của file (lấy từ Drive). chunks: iterable (đồng bộ hoặc bất đồng bộ) của Uint8Array.
    async addFile(name, size, dos, chunks) {
      if (size >= 0xffffffff) throw new Error(`File "${name}" lớn hơn 4 GB, không đưa được vào zip`);
      const nameB = new TextEncoder().encode(name), offset = this.pos;
      const h = new DataView(new ArrayBuffer(30));
      h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint16(6, 0x0808, true); // bit 3: có data descriptor, bit 11: UTF-8
      h.setUint16(8, 0, true); h.setUint16(10, dos.time, true); h.setUint16(12, dos.date, true);
      h.setUint32(14, 0, true); h.setUint32(18, 0, true); h.setUint32(22, 0, true);
      h.setUint16(26, nameB.length, true); h.setUint16(28, 0, true);
      await this.put(new Uint8Array(h.buffer)); await this.put(nameB);
      let crc = 0, n = 0;
      for await (const c of chunks) { crc = crc32(c, crc); n += c.length; await this.put(c); }
      if (n !== size) throw new Error(`File "${name}": nhận ${n} byte, mong đợi ${size}`);
      const dd = new DataView(new ArrayBuffer(16));
      dd.setUint32(0, 0x08074b50, true); dd.setUint32(4, crc, true); dd.setUint32(8, n, true); dd.setUint32(12, n, true);
      await this.put(new Uint8Array(dd.buffer));
      this.entries.push({ nameB, crc, size: n, offset, dos });
    }
    async finish() {
      const cdStart = this.pos;
      for (const e of this.entries) {
        const big = e.offset >= this.z64At, elen = big ? 12 : 0;
        const c = new DataView(new ArrayBuffer(46));
        c.setUint32(0, 0x02014b50, true); c.setUint16(4, 45, true); c.setUint16(6, big ? 45 : 20, true); c.setUint16(8, 0x0808, true);
        c.setUint16(10, 0, true); c.setUint16(12, e.dos.time, true); c.setUint16(14, e.dos.date, true);
        c.setUint32(16, e.crc, true); c.setUint32(20, e.size, true); c.setUint32(24, e.size, true);
        c.setUint16(28, e.nameB.length, true); c.setUint16(30, elen, true); c.setUint16(32, 0, true);
        c.setUint16(34, 0, true); c.setUint16(36, 0, true); c.setUint32(38, 0, true);
        c.setUint32(42, big ? 0xffffffff : e.offset, true);
        await this.put(new Uint8Array(c.buffer)); await this.put(e.nameB);
        if (big) {
          const x = new DataView(new ArrayBuffer(12));
          x.setUint16(0, 1, true); x.setUint16(2, 8, true); x.setBigUint64(4, BigInt(e.offset), true);
          await this.put(new Uint8Array(x.buffer));
        }
      }
      const cdSize = this.pos - cdStart, n = this.entries.length;
      const z64 = n >= 0xffff || cdStart >= this.z64At || cdSize >= this.z64At;
      if (z64) {
        const eocdPos = this.pos;
        const r = new DataView(new ArrayBuffer(56 + 20));
        r.setUint32(0, 0x06064b50, true); r.setBigUint64(4, 44n, true); r.setUint16(12, 45, true); r.setUint16(14, 45, true);
        r.setUint32(16, 0, true); r.setUint32(20, 0, true); r.setBigUint64(24, BigInt(n), true); r.setBigUint64(32, BigInt(n), true);
        r.setBigUint64(40, BigInt(cdSize), true); r.setBigUint64(48, BigInt(cdStart), true);
        r.setUint32(56, 0x07064b50, true); r.setUint32(60, 0, true); r.setBigUint64(64, BigInt(eocdPos), true); r.setUint32(72, 1, true);
        await this.put(new Uint8Array(r.buffer));
      }
      const e = new DataView(new ArrayBuffer(22));
      e.setUint32(0, 0x06054b50, true); e.setUint16(4, 0, true); e.setUint16(6, 0, true);
      e.setUint16(8, z64 ? 0xffff : n, true); e.setUint16(10, z64 ? 0xffff : n, true);
      e.setUint32(12, z64 ? 0xffffffff : cdSize, true); e.setUint32(16, z64 ? 0xffffffff : cdStart, true); e.setUint16(20, 0, true);
      await this.put(new Uint8Array(e.buffer));
    }
  }

  const api = { RAW, SIDE, LOG, OFFSETS, HEAD_BYTES, extOf, stemOf, isRaw, isXmp, isWanted, hasExif, captureTime, mtimeTime,
    groupItems, makePlan, fmtTime, parseOffset, fmtOffset, crc32, dosDateTime, ZipWriter };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.RawCore = api;
})(typeof window !== "undefined" ? window : globalThis);

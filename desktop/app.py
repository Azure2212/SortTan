# -*- coding: utf-8 -*-
"""Sắp xếp & đổi tên ảnh RAW theo giờ chụp, cho buổi chụp nhiều máy (Windows / macOS)."""
import json, queue, sys, threading
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import raw_core as rc

APP_NAME = "Sắp xếp & đổi tên ảnh RAW"
VERSION = "0.1.0"


def fmt_dt(t):
    return f"{t:%d/%m/%Y %H:%M:%S}"


def fmt_size(b):
    return f"{b / 1e9:.2f} GB" if b >= 1e9 else f"{b / 1e6:.1f} MB" if b >= 1e6 else f"{max(1, round(b / 1e3))} KB"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME} v{VERSION}")
        self.sc = max(1.0, self.winfo_fpixels("1i") / 96)  # độ phóng đại màn hình (Windows), Mac giữ 1.0
        S = lambda x: int(x * self.sc)
        self.geometry(f"{S(1040)}x{S(720)}")
        self.minsize(S(820), S(560))
        self.root_dir = None
        self.files, self.infos, self.items, self.plan = [], {}, [], []
        self.offsets = {}
        self.q = queue.Queue()
        self.working = False
        self.cancel_flag = False

        self.name = tk.StringVar(value="Anh")
        self.start = tk.StringVar(value="1")
        self.time_only = tk.BooleanVar()
        self.recursive = tk.BooleanVar()
        self.offset_text = tk.StringVar()
        self.folder_text = tk.StringVar(value="(chưa chọn thư mục)")

        top = ttk.Frame(self, padding=(10, 10, 10, 4)); top.pack(fill="x")
        self.btn_choose = ttk.Button(top, text="Chọn thư mục...", command=self.choose)
        self.btn_choose.pack(side="left")
        self.btn_rescan = ttk.Button(top, text="Quét lại", command=self.start_scan, state="disabled")
        self.btn_rescan.pack(side="left", padx=6)
        ttk.Label(top, textvariable=self.folder_text, foreground="#555").pack(side="left", padx=6)

        opt = ttk.Frame(self, padding=(10, 2)); opt.pack(fill="x")
        ttk.Label(opt, text="Tên:").pack(side="left")
        ttk.Entry(opt, textvariable=self.name, width=16).pack(side="left", padx=(4, 12))
        ttk.Label(opt, text="Bắt đầu từ:").pack(side="left")
        ttk.Entry(opt, textvariable=self.start, width=6).pack(side="left", padx=(4, 12))
        ttk.Checkbutton(opt, text="Chỉ xét giờ:phút:giây (bỏ qua ngày)", variable=self.time_only,
                        command=self.preview).pack(side="left", padx=(0, 12))
        ttk.Checkbutton(opt, text="Gồm cả thư mục con", variable=self.recursive,
                        command=self.start_scan).pack(side="left")

        cams = ttk.LabelFrame(self, text="Máy ảnh trong thư mục (chỉnh đồng hồ lệch)", padding=8)
        cams.pack(fill="x", padx=10, pady=6)
        self.cam_tree = ttk.Treeview(cams, columns=("cam", "n", "range", "off"), show="headings", height=4, selectmode="browse")
        for col, text, w, anchor in (("cam", "Máy", 330, "w"), ("n", "Số ảnh", 70, "e"),
                                     ("range", "Khoảng giờ chụp", 290, "w"), ("off", "Độ lệch", 90, "w")):
            self.cam_tree.heading(col, text=text); self.cam_tree.column(col, width=S(w), anchor=anchor)
        self.cam_tree.pack(fill="x")
        self.cam_tree.bind("<<TreeviewSelect>>", self.on_cam_select)
        row = ttk.Frame(cams); row.pack(fill="x", pady=(6, 0))
        ttk.Label(row, text="Độ lệch cho máy đang chọn:").pack(side="left")
        self.off_entry = ttk.Entry(row, textvariable=self.offset_text, width=12); self.off_entry.pack(side="left", padx=6)
        self.off_entry.bind("<Return>", lambda e: self.apply_offset())
        ttk.Button(row, text="Áp dụng", command=self.apply_offset).pack(side="left")
        ttk.Label(cams, foreground="#555", wraplength=S(980), justify="left",
                  text="Độ lệch được CỘNG THÊM vào giờ chụp của máy đó trước khi sắp xếp. Ví dụ máy B chạy chậm 2 phút 10 giây thì nhập +2:10. "
                       "Dạng nhập: +2:10 (phút:giây), -1:00:00 (giờ:phút:giây), +130 (giây). Độ lệch được lưu trong thư mục nên dùng chung cho cả nhóm."
                  ).pack(fill="x", pady=(6, 0))

        mid = ttk.Frame(self, padding=(10, 0)); mid.pack(fill="both", expand=True)
        self.table = ttk.Treeview(mid, columns=("old", "time", "new", "cam", "src"), show="headings")
        for col, text, w in (("old", "Tên cũ", 230), ("time", "Thời gian chụp", 150), ("new", "Tên mới", 170),
                             ("cam", "Máy", 260), ("src", "Nguồn giờ", 110)):
            self.table.heading(col, text=text); self.table.column(col, width=S(w))
        sb = ttk.Scrollbar(mid, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=sb.set)
        self.table.pack(side="left", fill="both", expand=True); sb.pack(side="left", fill="y")

        bot = ttk.Frame(self, padding=10); bot.pack(fill="x")
        self.status = ttk.Label(bot, text="Chọn thư mục chứa ảnh RAW (thư mục Drive chung đã đồng bộ về máy, hoặc bất kỳ thư mục nào).")
        self.status.pack(side="left")
        self.btn_apply = ttk.Button(bot, text="ĐỔI TÊN", command=self.apply, state="disabled"); self.btn_apply.pack(side="right")
        self.btn_zip = ttk.Button(bot, text="Nén zip...", command=self.make_zip, state="disabled"); self.btn_zip.pack(side="right", padx=6)
        self.btn_undo = ttk.Button(bot, text="Hoàn tác", command=self.undo, state="disabled"); self.btn_undo.pack(side="right")
        self.btn_stop = ttk.Button(bot, text="Dừng", command=self.stop); self.btn_stop.pack(side="right", padx=6); self.btn_stop.pack_forget()
        self.progress = ttk.Progressbar(self, mode="determinate"); self.progress.pack(fill="x", padx=10, pady=(0, 8)); self.progress.pack_forget()

        self.name.trace_add("write", lambda *a: self.preview())
        self.start.trace_add("write", lambda *a: self.preview())
        self.after(100, self.poll)

    # ------------------------------------------------------------ trạng thái
    def set_status(self, text):
        self.status.config(text=text)

    def set_working(self, on):
        self.working = on
        if on:
            self.cancel_flag = False
            self.btn_stop.pack(side="right", padx=6)
            self.progress.pack(fill="x", padx=10, pady=(0, 8)); self.progress["value"] = 0
        else:
            self.btn_stop.pack_forget(); self.progress.pack_forget()
        self.refresh_buttons()

    def refresh_buttons(self):
        idle = not self.working
        has = bool(self.root_dir)
        self.btn_choose.config(state="normal" if idle else "disabled")
        self.btn_rescan.config(state="normal" if idle and has else "disabled")
        self.btn_apply.config(state="normal" if idle and any(r["path"] != r["new_path"] for r in self.plan) else "disabled")
        self.btn_undo.config(state="normal" if idle and has else "disabled")
        self.btn_zip.config(state="normal" if idle and self.files else "disabled")

    def stop(self):
        self.cancel_flag = True

    # ------------------------------------------------------------ chạy nền
    def run_bg(self, fn):
        def runner():
            try:
                self.q.put(("result", fn()))
            except InterruptedError:
                self.q.put(("cancelled", None))
            except rc.Cancelled:
                self.q.put(("cancelled", None))
            except Exception as ex:
                self.q.put(("error", ex))
        threading.Thread(target=runner, daemon=True).start()

    def poll(self):
        try:
            while True:
                kind, data = self.q.get_nowait()
                if kind == "progress":
                    text, a, b = data
                    self.set_status(text)
                    self.progress["maximum"] = max(1, b); self.progress["value"] = a
                elif kind == "result":
                    cb = self.on_result; self.on_result = None
                    self.set_working(False)
                    if cb:
                        cb(data)
                elif kind == "cancelled":
                    self.on_result = None
                    self.set_working(False); self.set_status("Đã dừng.")
                elif kind == "error":
                    self.on_result = None
                    self.set_working(False)
                    self.set_status("Có lỗi.")
                    messagebox.showerror("Lỗi", str(data))
        except queue.Empty:
            pass
        self.after(100, self.poll)

    on_result = None

    # ------------------------------------------------------------ chọn & quét
    def choose(self):
        d = filedialog.askdirectory(title="Chọn thư mục chứa ảnh")
        if d:
            self.root_dir = Path(d)
            self.folder_text.set(str(self.root_dir))
            self.start_scan()

    def start_scan(self):
        if not self.root_dir or self.working:
            return
        root, recursive = self.root_dir, self.recursive.get()
        self.offsets = {k: v for k, v in rc.read_json(root / rc.OFFSETS, {}).items() if isinstance(v, (int, float))}
        self.set_working(True); self.set_status("Đang đọc danh sách file...")

        def work():
            return rc.scan_folder(root, recursive,
                                  progress=lambda i, n: self.q.put(("progress", (f"Đang đọc giờ chụp {i}/{n}...", i, n))),
                                  cancel=lambda: self.cancel_flag)

        def done(res):
            self.files, self.infos = res
            self.items = rc.group_items(self.files, self.infos, root, recursive)
            self.render_cams()
            self.preview()
        self.on_result = done
        self.run_bg(work)

    # ------------------------------------------------------------ máy ảnh & độ lệch
    def render_cams(self):
        self.cam_tree.delete(*self.cam_tree.get_children())
        g = {}
        for it in self.items:
            c = g.setdefault(it["cam"], [0, it["t"], it["t"]])
            c[0] += 1; c[1] = min(c[1], it["t"]); c[2] = max(c[2], it["t"])
        for cam, (n, lo, hi) in sorted(g.items()):
            self.cam_tree.insert("", "end", iid=cam, values=(cam, n, f"{fmt_dt(lo)}  →  {fmt_dt(hi)}", rc.fmt_offset(self.offsets.get(cam, 0))))
        self.offset_text.set("")

    def on_cam_select(self, _e=None):
        sel = self.cam_tree.selection()
        if sel:
            self.offset_text.set(rc.fmt_offset(self.offsets.get(sel[0], 0)))

    def apply_offset(self):
        sel = self.cam_tree.selection()
        if not sel:
            messagebox.showinfo("Độ lệch giờ", "Hãy bấm chọn một máy trong bảng trước.")
            return
        v = rc.parse_offset(self.offset_text.get())
        if v is None:
            messagebox.showerror("Độ lệch giờ", "Sai định dạng. Ví dụ: +2:10 (phút:giây), -1:00:00 (giờ:phút:giây), +130 (giây).")
            return
        cam = sel[0]
        if v:
            self.offsets[cam] = v
        else:
            self.offsets.pop(cam, None)
        try:
            (self.root_dir / rc.OFFSETS).write_text(json.dumps(self.offsets, ensure_ascii=False), "utf-8")
        except OSError as ex:
            messagebox.showwarning("Độ lệch giờ", f"Không lưu được độ lệch vào thư mục: {ex}")
        self.cam_tree.set(cam, "off", rc.fmt_offset(v))
        self.preview()

    # ------------------------------------------------------------ xem trước
    def preview(self):
        self.table.delete(*self.table.get_children())
        self.plan = []
        if not self.root_dir:
            return
        rows, err = rc.make_plan(self.items, self.name.get(), self.start.get(), self.time_only.get(), self.offsets)
        if err:
            self.set_status(err); self.refresh_buttons(); return
        self.plan = rows
        for r in rows:
            self.table.insert("", "end", values=(r["path"].relative_to(self.root_dir).as_posix(), fmt_dt(r["t"]),
                                                  r["new_path"].name, r["cam"], r["src"]))
        n_changed = sum(1 for r in rows if r["path"] != r["new_path"])
        self.set_status(f"{len(self.items)} ảnh, {len(rows)} file ({n_changed} file sẽ đổi tên)" if rows else "Thư mục này chưa có ảnh RAW/JPG.")
        self.refresh_buttons()

    # ------------------------------------------------------------ đổi tên / hoàn tác
    def apply(self):
        changed = [r for r in self.plan if r["path"] != r["new_path"]]
        if not changed:
            return
        if not messagebox.askyesno("Xác nhận", f"Đổi tên {len(changed)} file trong\n{self.root_dir}\n\nCó thể bấm Hoàn tác sau đó."):
            return
        try:
            n = rc.apply_rename(self.root_dir, self.plan)
        except Exception as ex:
            messagebox.showerror("Lỗi", str(ex))
        else:
            messagebox.showinfo("Xong", f"Đã đổi tên {n} file.")
        self.start_scan()

    def undo(self):
        if not self.root_dir:
            return
        if not messagebox.askyesno("Hoàn tác", "Trả lại tên cũ cho lần đổi tên gần nhất?"):
            return
        try:
            n = rc.undo_rename(self.root_dir)
        except Exception as ex:
            messagebox.showerror("Lỗi", str(ex))
        else:
            messagebox.showinfo("Hoàn tác", f"Đã trả lại tên cũ cho {n} file." if n else "Chưa có gì để hoàn tác.")
        self.start_scan()

    # ------------------------------------------------------------ nén zip
    def make_zip(self):
        if not self.root_dir or not self.files:
            return
        dest = filedialog.asksaveasfilename(title="Lưu file zip", defaultextension=".zip", initialfile=self.root_dir.name + ".zip",
                                            filetypes=[("ZIP", "*.zip")])
        if not dest:
            return
        root = self.root_dir
        entries = []
        for p in self.files:
            arc = p.relative_to(root).as_posix()
            entries.append((p, arc, self.infos[p][0] if p in self.infos else None))
        total = sum(p.stat().st_size for p, _, _ in entries)
        self.set_working(True); self.set_status("Đang nén zip...")

        def work():
            rc.write_zip(dest, entries, progress=lambda a, b: self.q.put(("progress", (f"Đang ghi zip... {fmt_size(a)} / {fmt_size(b)}", a, b))),
                         cancel=lambda: self.cancel_flag)
            return dest

        def done(path):
            self.set_status(f"Đã lưu zip: {path} ({len(entries)} file, {fmt_size(total)})")
            messagebox.showinfo("Xong", f"Đã lưu zip:\n{path}\n\nZip chứa tên file hiện tại. Nếu chưa đổi tên thì bấm ĐỔI TÊN trước rồi nén lại.")
        self.on_result = done
        self.run_bg(work)


def main():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    App().mainloop()


if __name__ == "__main__":
    main()

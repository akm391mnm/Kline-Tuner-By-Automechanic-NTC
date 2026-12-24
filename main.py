"""Kline Tuner By Automechanic NTC - Windows live graph."""
import colorsys
import csv
import os
import queue
import sys
import threading
import time
import tkinter as tk
from collections import deque
from pathlib import Path
from tkinter import filedialog, ttk

import serial
from serial.tools import list_ports

import settings
from kline import Ecu, afr, decode17

VERSION = "0.6"
SERIES = [("RPM", "RPM", 0, 10000, 0, "#D2562B"), ("TPS %", "TPS %", 0, 100, 0, "#2F6B3A"),
          ("ECT °C", "ECT °C", 0, 120, 0, "#C28A1A"), ("INJ ms", "INJ ms", 0, 10, 2, "#2D5F8A"),
          ("BATT V", "BATT V", 10, 15, 1, "#14A8A0"), ("AFR", "AFR", 10, 18, 2, "#8E5BD0"),
          ("IGN °", "IGN °", -10, 45, 1, "#D9822B")]
LOG_DIR = Path.home() / "Documents" / "KlineTuner Runs"


def fmt(v, digits):
    return "--" if v is None else f"{v:.{digits}f}"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Kline Tuner By Automechanic NTC v{VERSION}")
        self.geometry("1100x640")
        self.minsize(900, 600)
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        if os.name == "nt":
            self.iconbitmap(default=os.path.join(base, "icon.ico"))
        self.msgs, self.stop, self.worker = queue.Queue(), threading.Event(), None
        self.live = deque()          # (time, {key: value}) for the last 60 s
        self.rec = self.run_data = None
        self.window = 30
        self.visible = [True] * len(SERIES)
        self.cfg = settings.load()
        self.port_text, self.reading = "", False
        self.build()
        self.refresh()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(30, self.poll)

    def build(self):
        """(Re)create the main screen with the current colors."""
        ports = ()
        if hasattr(self, "root_frame"):
            ports, self.port_text = self.port["values"], self.port.get()
            status = self.status["text"]
            self.root_frame.destroy()
        else:
            status = "เสียบสาย FTDI แล้วเลือกพอร์ต COM"
        C = self.c = self.cfg["colors"]
        BG, CARD, TEXT, SUB, LINE = C["BG"], C["CARD"], C["TEXT"], C["SUB"], C["LINE"]
        self.configure(bg=BG)
        root = self.root_frame = tk.Frame(self, bg=BG)
        root.pack(fill="both", expand=True)

        bar = tk.Frame(root, bg=BG)
        bar.pack(fill="x", padx=12, pady=8)
        self.port = ttk.Combobox(bar, width=34, state="readonly")
        self.port.pack(side="left")
        self.port["values"] = ports
        self.port.set(self.port_text)
        self.button(bar, "รีเฟรช", self.refresh)
        self.read_btn = self.button(bar, "หยุดอ่านค่า" if self.reading else "เริ่มอ่านค่า", self.toggle)
        self.rec_btn = self.button(bar, "● เริ่มบันทึก", self.record)
        self.button(bar, "📂 เปิดรัน", self.open_run)
        self.live_btn = self.button(bar, "กลับไปดูสด", self.back_live)
        self.button(bar, "⚙ ตั้งค่า", lambda: settings.open_window(self, VERSION), side="right")
        self.win_btn = self.button(bar, f"หน้าต่าง {self.window} วิ", self.next_window, side="right")

        self.status = tk.Label(root, bg=BG, fg=SUB, anchor="w", text=status)
        self.status.pack(side="bottom", fill="x", padx=12, pady=(0, 6))

        side = tk.Frame(root, bg=BG, width=250)
        side.pack(side="right", fill="y", padx=(0, 12))
        side.pack_propagate(False)
        self.values, self.bars, self.cards = [], [], []
        for i, (_, name, *_r) in enumerate(SERIES):
            color = self.color(i)
            card = tk.Frame(side, bg=CARD, highlightthickness=2, highlightbackground=color if self.visible[i] else CARD, cursor="hand2")
            card.pack(fill="both", expand=True, pady=(0, 6))
            label = tk.Label(card, text="● " + name, bg=CARD, fg=color, font=("Segoe UI", 11, "bold"))
            value = tk.Label(card, text="--", bg=CARD, fg=TEXT, font=("Segoe UI", 22, "bold"))
            gauge = tk.Canvas(card, height=5, bg=LINE, highlightthickness=0)
            gauge.pack(side="bottom", fill="x", padx=8, pady=(0, 6))
            label.pack(side="left", padx=8)
            value.pack(side="right", padx=8)
            for w in (card, label, value, gauge):
                w.bind("<Button-1>", lambda _e, i=i, c=card: self.flip(i, c))
            self.values.append(value)
            self.bars.append(gauge)
            self.cards.append(card)

        self.graph = tk.Canvas(root, bg=CARD, highlightthickness=0)
        self.graph.pack(side="left", fill="both", expand=True, padx=12, pady=(0, 6))

    def color(self, i):
        return self.cfg["colors"][SERIES[i][0].split()[0]]

    def rainbow(self, offset=0.0):
        rgb = colorsys.hsv_to_rgb((time.monotonic() / 4 + offset) % 1, 0.85, 0.9)
        return "#%02x%02x%02x" % tuple(int(x * 255) for x in rgb)

    def accent(self):
        return self.rainbow() if "accent" in self.cfg["rgb"] else self.c["ACCENT"]

    def button(self, parent, text, command, side="left"):
        b = tk.Button(parent, text=text, command=command, bg=self.c["CARD"], fg=self.c["TEXT"], relief="flat", padx=10, pady=3)
        b.pack(side=side, padx=4)
        return b

    def flip(self, i, card):
        self.visible[i] = not self.visible[i]
        card["highlightbackground"] = self.color(i) if self.visible[i] else self.c["CARD"]

    def refresh(self):
        ports = sorted(list_ports.comports(), key=lambda p: p.vid != 0x0403)  # FTDI first
        self.port["values"] = [f"{p.device} - {p.description}" for p in ports]
        if ports:
            self.port.current(0)
        else:
            self.port.set("")

    def next_window(self):
        self.window = {10: 30, 30: 60, 60: 10}[self.window]
        self.win_btn["text"] = f"หน้าต่าง {self.window} วิ"

    def toggle(self):
        if self.worker and self.worker.is_alive():
            self.stop.set()
        elif self.port.get():
            self.stop.clear()
            self.worker = threading.Thread(target=self.run, args=(self.port.get().split()[0],), daemon=True)
            self.worker.start()
            self.reading = True
            self.read_btn["text"] = "หยุดอ่านค่า"

    def record(self):
        if self.rec is None:
            if not (self.worker and self.worker.is_alive()):
                self.toggle()
            if not (self.worker and self.worker.is_alive()):
                self.status["text"] = "ต้องเลือกพอร์ตก่อนถึงจะบันทึกได้"
                return
            self.run_data, self.rec = None, []
            return
        rows, self.rec = self.rec, None
        if len(rows) < 2:
            self.status["text"] = "ข้อมูลน้อยเกินไป ไม่ได้บันทึกรัน"
            return
        start = rows[0][0]
        self.run_data = [(t - start, d) for t, d in rows]
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            path = LOG_DIR / time.strftime("run_%Y%m%d_%H%M%S.csv")
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                out = csv.writer(f)
                out.writerow(["sec"] + [s[0] for s in SERIES])
                for t, d in self.run_data:
                    out.writerow([f"{t:.3f}"] + [d.get(s[0], "") for s in SERIES])
            self.status["text"] = f"บันทึกแล้ว: {path}"
        except OSError as e:
            self.status["text"] = f"บันทึกไฟล์ไม่ได้: {e}"

    def open_run(self):
        path = filedialog.askopenfilename(initialdir=LOG_DIR, filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8-sig") as f:
                data = [(float(r["sec"]), {k: float(v) for k, v in r.items() if k != "sec" and v})
                        for r in csv.DictReader(f)]
        except (OSError, ValueError, KeyError) as e:
            self.status["text"] = f"อ่านไฟล์รันนี้ไม่ได้: {e}"
            return
        if data:
            self.run_data = data

    def back_live(self):
        self.run_data = None

    def draw(self):
        c, now = self.graph, time.monotonic()
        c.delete("all")
        C = self.c
        TEXT, SUB, LINE = C["TEXT"], C["SUB"], C["LINE"]
        x0, x1, y0, y1 = 48, c.winfo_width() - 16, 34, c.winfo_height() - 24
        if x1 <= x0 or y1 <= y0:
            return
        run = self.run_data
        data = run or self.live
        start = 0 if run else now - self.window
        span = max(run[-1][0], 1) if run else self.window
        fresh = not run and bool(self.live) and now - self.live[-1][0] < 2.5
        for i in range(5):
            y = y1 - (y1 - y0) * i / 4
            c.create_line(x0, y, x1, y, fill=LINE)
        for i in range(6):
            x = x0 + (x1 - x0) * i / 5
            c.create_line(x, y0, x, y1, fill=LINE)
            text = f"{span * i / 5:.1f}s" if run else ("ตอนนี้" if i == 5 else f"-{self.window * (5 - i) / 5:.0f}s")
            c.create_text(x, y1 + 12, text=text, fill=SUB, anchor="e" if i == 5 else "center")
        title = "รันที่บันทึก" if run else "REC" if self.rec is not None else "LIVE" if fresh else "ไม่มีข้อมูลเข้า"
        c.create_text(x0, 16, text="กราฟค่าสด", anchor="w", fill=TEXT, font=("Segoe UI", 14, "bold"))
        c.create_text(x1, 16, text="● " + title, anchor="e", font=("Segoe UI", 11, "bold"),
                      fill="#D50000" if title == "REC" else self.accent())
        shown = [s for s, on in zip(SERIES, self.visible) if on]
        for key, _, lo, hi, digits, _c in shown:
            color = self.cfg["colors"][key.split()[0]]
            if len(shown) == 1:  # one line only: label the left axis with real values
                for k in range(5):
                    c.create_text(x0 - 6, y1 - (y1 - y0) * k / 4, anchor="e", fill=color,
                                  text=fmt(lo + (hi - lo) * k / 4, digits))
            points = []
            for t, d in data:
                v = d.get(key)
                if t >= start and v is not None:
                    ratio = min(max((v - lo) / (hi - lo), 0), 1)
                    points += [x0 + (t - start) / span * (x1 - x0), y1 - ratio * (y1 - y0)]
            if points:
                x, y = (x1 if fresh else points[-2]), points[-1]
                if fresh:
                    points += [x, y]
                if len(points) >= 4:
                    c.create_line(points, fill=color, width=3, capstyle="round", joinstyle="round")
                c.create_oval(x - 4, y - 4, x + 4, y + 4, fill=color, outline="")

    def show_values(self):
        fresh = bool(self.live) and time.monotonic() - self.live[-1][0] < 2.5
        latest = self.live[-1][1] if fresh else {}
        for i, (key, name, lo, hi, digits, _c) in enumerate(SERIES):
            color = self.color(i)
            if "borders" in self.cfg["rgb"] and self.visible[i]:
                self.cards[i]["highlightbackground"] = self.rainbow(i / len(SERIES))
            if "bars" in self.cfg["rgb"]:
                color = self.rainbow(i / len(SERIES))
            if self.run_data:  # viewing a run: show its maximum
                found = [d[key] for _, d in self.run_data if d.get(key) is not None]
                v = max(found, default=None)
            else:
                v = latest.get(key)
            self.values[i]["text"] = fmt(v, digits)
            self.bars[i].delete("all")
            if v is not None:
                width = self.bars[i].winfo_width() * min(max((v - lo) / (hi - lo), 0), 1)
                self.bars[i].create_rectangle(0, 0, width, 6, fill=color, outline="")

    def run(self, name):
        try:
            with serial.Serial(name, 10400, timeout=0.01, write_timeout=0.5) as port:
                ecu, awake = Ecu(port), False
                while not self.stop.is_set():
                    if not awake:
                        self.msgs.put(("status", "กำลังปลุก ECU..."))
                        ecu.wake()
                    payload = ecu.table(0x17)
                    awake = payload is not None
                    if not awake:
                        self.msgs.put(("status", "ECU ไม่ตอบ - เช็กสวิตช์กุญแจและสาย"))
                        self.stop.wait(0.5)
                        continue
                    data = decode17(payload)
                    o2 = ecu.table(0x20)
                    if o2:
                        data["AFR"] = afr(o2[0] * 5 / 255)
                    self.msgs.put(("data", (time.monotonic(), data)))
                    self.msgs.put(("status", "0x17: " + payload.hex(" ").upper()))
                    time.sleep(0.02)
            self.msgs.put(("status", "หยุดแล้ว"))
        except (serial.SerialException, OSError) as e:
            self.msgs.put(("status", f"พอร์ตมีปัญหา: {e}"))
        self.msgs.put(("done", None))

    def poll(self):
        while not self.msgs.empty():
            kind, value = self.msgs.get()
            if kind == "status":
                self.status["text"] = value
            elif kind == "data":
                self.live.append(value)
                if self.rec is not None:
                    self.rec.append(value)
            else:
                self.reading = False
                self.read_btn["text"] = "เริ่มอ่านค่า"
                if self.rec is not None:
                    self.record()  # cable pulled or stopped: close and save the run
        while self.live and time.monotonic() - self.live[0][0] > 62:
            self.live.popleft()
        self.rec_btn["text"] = "■ หยุดบันทึก" if self.rec is not None else "● เริ่มบันทึก"
        self.draw()
        self.show_values()
        self.after(50, self.poll)

    def close(self):
        self.stop.set()
        if self.worker:
            self.worker.join(1)
        if self.rec is not None:
            self.record()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()

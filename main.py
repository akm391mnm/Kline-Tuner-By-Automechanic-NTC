"""Kline Tuner By Automechanic NTC - Windows live data."""
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk

import serial
from serial.tools import list_ports

from kline import Ecu, afr, decode17

VERSION = "0.1"
FIELDS = ["RPM", "TPS %", "ECT °C", "INJ ms", "IGN °", "BATT V", "O2 V", "AFR"]


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Kline Tuner By Automechanic NTC v{VERSION}")
        self.geometry("760x420")
        self.msgs = queue.Queue()
        self.stop = threading.Event()
        self.worker = None

        bar = ttk.Frame(self, padding=8)
        bar.pack(fill="x")
        self.port = ttk.Combobox(bar, width=40, state="readonly")
        self.port.pack(side="left")
        ttk.Button(bar, text="รีเฟรช", command=self.refresh).pack(side="left", padx=4)
        self.button = ttk.Button(bar, text="เริ่มอ่าน", command=self.toggle)
        self.button.pack(side="left")

        grid = ttk.Frame(self, padding=8)
        grid.pack(fill="both", expand=True)
        self.values = {}
        for i, name in enumerate(FIELDS):
            box = ttk.LabelFrame(grid, text=name, padding=8)
            box.grid(row=i // 4, column=i % 4, sticky="nsew", padx=4, pady=4)
            self.values[name] = ttk.Label(box, text="--", font=("Segoe UI", 28, "bold"))
            self.values[name].pack()
            grid.columnconfigure(i % 4, weight=1)
            grid.rowconfigure(i // 4, weight=1)

        self.status = ttk.Label(self, padding=8, text="เสียบสาย FTDI แล้วเลือกพอร์ต COM")
        self.status.pack(fill="x")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()
        self.after(30, self.poll)

    def refresh(self):
        ports = sorted(list_ports.comports(), key=lambda p: p.vid != 0x0403)  # FTDI first
        self.port["values"] = [f"{p.device} - {p.description}" for p in ports]
        if ports:
            self.port.current(0)
        else:
            self.port.set("")

    def toggle(self):
        if self.worker and self.worker.is_alive():
            self.stop.set()
        elif self.port.get():
            self.stop.clear()
            self.worker = threading.Thread(target=self.run, args=(self.port.get().split()[0],), daemon=True)
            self.worker.start()
            self.button["text"] = "หยุด"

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
                        self.msgs.put(("data", {}))
                        self.msgs.put(("status", "ECU ไม่ตอบ - เช็กสวิตช์กุญแจและสาย"))
                        self.stop.wait(0.5)
                        continue
                    data = decode17(payload)
                    o2 = ecu.table(0x20)
                    if o2:
                        data["O2 V"] = o2[0] * 5 / 255
                        data["AFR"] = afr(data["O2 V"])
                    self.msgs.put(("data", data))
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
            elif kind == "done":
                self.button["text"] = "เริ่มอ่าน"
            else:
                for name, label in self.values.items():
                    v = value.get(name)
                    digits = 0 if name in ("RPM", "ECT °C") else 2
                    label["text"] = "--" if v is None else f"{v:.{digits}f}"
        self.after(30, self.poll)

    def close(self):
        self.stop.set()
        if self.worker:
            self.worker.join(1)
        self.destroy()


if __name__ == "__main__":
    App().mainloop()

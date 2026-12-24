"""Saved colors, the settings window and the in-app updater."""
import hashlib
import json
import os
import sys
import tempfile
import threading
import tkinter as tk
import urllib.request
from pathlib import Path
from tkinter import colorchooser, messagebox, ttk

from themes import PRESETS

CONFIG = Path.home() / ".klinetuner.json"
API = "https://api.github.com/repos/akm391mnm/Kline-Tuner-By-Automechanic-NTC/releases/tags/latest"
NAMES = {"BG": "พื้นหลังแอป", "CARD": "การ์ด / กล่อง", "TEXT": "ตัวอักษรหลัก", "SUB": "ตัวอักษรรอง",
         "LINE": "เส้นคั่น", "ACCENT": "สีเน้น", "RPM": "RPM", "TPS": "TPS", "ECT": "ECT",
         "INJ": "INJ", "BATT": "BATT", "AFR": "AFR", "IGN": "IGN"}
RGB_PARTS = {"accent": "สีเน้น", "bars": "แถบค่า", "borders": "ขอบการ์ด"}


def preset(name):
    values = PRESETS[name].split()
    colors = {k: "#" + v for k, v in zip(list(NAMES)[:10], values)}
    colors.update(BATT="#14A8A0", AFR="#8E5BD0", IGN="#D9822B")
    return colors


def load():
    cfg = {"colors": preset(next(iter(PRESETS))), "rgb": []}
    try:
        saved = json.loads(CONFIG.read_text(encoding="utf-8"))
        cfg["colors"].update(saved.get("colors", {}))
        cfg["rgb"] = saved.get("rgb", [])
    except (OSError, ValueError):
        pass
    return cfg


def save(cfg):
    try:
        CONFIG.write_text(json.dumps(cfg), encoding="utf-8")
    except OSError:
        pass


def fetch_update(version):
    """Download the newer installer to the temp folder. Returns its path, or None if already latest."""
    with urllib.request.urlopen(API, timeout=15) as r:
        release = json.load(r)
    latest = release["name"].removeprefix("v")
    if tuple(map(int, latest.split("."))) <= tuple(map(int, version.split("."))):
        return None
    asset = next(a for a in release["assets"] if a["name"] == "KlineTuner_Setup.exe")
    with urllib.request.urlopen(asset["browser_download_url"], timeout=120) as r:
        data = r.read()
    if hashlib.sha256(data).hexdigest() != asset["digest"].removeprefix("sha256:"):
        raise ValueError("ไฟล์ที่โหลดมาไม่ครบ")
    new = Path(tempfile.gettempdir()) / asset["name"]
    new.write_bytes(data)
    return new


def install(app, new):
    os.startfile(new)  # the installer asks for admin rights itself
    app.close()


def check_update(app, button, version):
    if not getattr(sys, "frozen", False):
        messagebox.showinfo("อัปเดต", "อัปเดตได้เฉพาะตัวที่ติดตั้งแล้ว", parent=button)
        return
    result = []

    def work():
        try:
            result.append(fetch_update(version))
        except Exception as e:  # shown to the user below
            result.append(e)

    def wait():
        if not result:
            app.after(200, wait)
            return
        if button.winfo_exists():
            button.config(state="normal", text="ตรวจหาอัปเดต")
        r = result[0]
        try:
            if isinstance(r, Exception):
                raise r
            if r is None:
                messagebox.showinfo("อัปเดต", "เป็นเวอร์ชันล่าสุดแล้ว")
            elif messagebox.askyesno("อัปเดต", "มีเวอร์ชันใหม่ ปิดโปรแกรมแล้วเปิดตัวติดตั้งเลยไหม"):
                install(app, r)
        except Exception as e:
            messagebox.showerror("อัปเดตไม่สำเร็จ", str(e))

    button.config(state="disabled", text="กำลังตรวจ...")
    threading.Thread(target=work, daemon=True).start()
    app.after(200, wait)


def open_window(app, version):
    win = tk.Toplevel(app)
    win.title("ตั้งค่า")
    win.transient(app)
    win.resizable(False, False)
    body = ttk.Frame(win, padding=14)
    body.pack(fill="both")
    ttk.Label(body, text=f"Kline Tuner v{version}").grid(row=0, column=0, sticky="w")
    update = ttk.Button(body, text="ตรวจหาอัปเดต")
    update.config(command=lambda: check_update(app, update, version))
    update.grid(row=0, column=1, sticky="ew")
    ttk.Label(body, text="ธีมสี").grid(row=1, column=0, sticky="w", pady=8)
    theme = ttk.Combobox(body, values=list(PRESETS), state="readonly")
    theme.grid(row=1, column=1)
    swatches = {}

    def changed():
        for key, b in swatches.items():
            b.config(bg=app.cfg["colors"][key])
        save(app.cfg)
        app.build()

    def use_preset(_event):
        app.cfg["colors"] = preset(theme.get())
        changed()

    def pick(key):
        color = colorchooser.askcolor(app.cfg["colors"][key], parent=win, title=NAMES[key])[1]
        if color:
            app.cfg["colors"][key] = color
            changed()

    theme.bind("<<ComboboxSelected>>", use_preset)
    for row, (key, name) in enumerate(NAMES.items(), 2):
        ttk.Label(body, text=name).grid(row=row, column=0, sticky="w")
        swatches[key] = tk.Button(body, width=8, bg=app.cfg["colors"][key], command=lambda k=key: pick(k))
        swatches[key].grid(row=row, column=1, sticky="w")
    ttk.Label(body, text="RGB วิ่ง").grid(row=15, column=0, sticky="w", pady=(8, 0))
    for row, (part, name) in enumerate(RGB_PARTS.items(), 15):
        var = tk.BooleanVar(win, part in app.cfg["rgb"])

        def flip(part=part, var=var):
            app.cfg["rgb"] = [p for p in app.cfg["rgb"] if p != part] + ([part] if var.get() else [])
            changed()

        ttk.Checkbutton(body, text=name, variable=var, command=flip).grid(row=row, column=1, sticky="w")

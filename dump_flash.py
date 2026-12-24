"""Stand-alone ROM-dump tool: Security Access + flash read (read-only).

Usage:
    python dump_flash.py COM5 output.bin

1. เปิดกุญแจ (engine off) ต่อสายไว้ก่อนรันคำสั่งนี้
2. รันคำสั่งนี้ — จะลองปลุก ECU และถามสถานะ
3. เมื่อโปรแกรมบอกว่า "ปิดกุญแจ" ให้ปิดกุญแจทันที รอ 2-3 วิ แล้วเปิดใหม่
4. โปรแกรมจะส่งรหัสปลดล็อกระหว่างที่กล่องกำลังสตาร์ตขึ้นมา
5. ถ้าเข้าสถานะ SECURE ได้ จะเริ่มดูดไฟล์ทันที
"""
import sys
import time

import serial

from kline import Ecu, checksum_ok, dump_flash, secure_state, send_password


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return
    port_name, out_path = sys.argv[1], sys.argv[2]
    with serial.Serial(port_name, 10400, timeout=0.01, write_timeout=0.5) as port:
        ecu = Ecu(port)
        print("กำลังปลุก ECU...")
        ecu.wake()
        if secure_state(port):
            print("อยู่ในสถานะ SECURE แล้ว (ไม่ต้องปลดล็อกซ้ำ)")
        else:
            input("พร้อมแล้วกด Enter แล้วปิดกุญแจทันที...")
            print("ปิดกุญแจ... รอเปิดใหม่ภายใน 10 วินาที")
            end = time.monotonic() + 10
            unlocked = False
            while time.monotonic() < end and not unlocked:
                send_password(port)
                ecu.wake()
                if secure_state(port):
                    unlocked = True
                time.sleep(0.2)
            if not unlocked:
                print("ปลดล็อกไม่สำเร็จ — ลองจับจังหวะเปิดกุญแจใหม่อีกครั้ง")
                return
            print("ปลดล็อกสำเร็จ (SECURE)")

        print("เริ่มดูดไฟล์...")
        n = dump_flash(port, out_path, progress=lambda done: print(f"\r{done} bytes", end=""))
        print(f"\nดูดได้ {n} bytes -> {out_path}")
        print("checksum:", "ผ่าน" if checksum_ok(out_path) else "ไม่ผ่าน — ไฟล์อาจไม่สมบูรณ์ อย่าเอาไปเขียนกลับ")


if __name__ == "__main__":
    main()

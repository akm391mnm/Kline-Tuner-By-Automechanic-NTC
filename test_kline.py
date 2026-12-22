from kline import afr, decode17, extract, frame

# K03 H01, key on / engine off
payload = bytes.fromhex("00001800964 2FFFFFFFF72000080800000000000".replace(" ", ""))
reply = frame(0x02, len(payload) + 5, 0x71, 0x17, *payload)
assert extract(frame(0x72, 0x05, 0x71, 0x17) + reply, 0x17) == payload
assert extract(reply[:-1], 0x17) is None
d = decode17(payload)
assert d["ECT °C"] == 26 and d["TPS %"] == 0 and abs(d["BATT V"] - 11.4) < 1e-9
assert frame(0x72, 0x05, 0x71, 0x20)[-1] == 0xF8
assert abs(afr(0.45) - 14.7) < 1e-9 and afr(3.0) == 10.0
print("ok")

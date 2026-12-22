"""Honda K-Line over FTDI: frames, wake/init and table decoding (from WaveKlineReader v1.39)."""
import time

AFR_TABLE = [(0.05, 17.5), (0.10, 16.5), (0.20, 15.7), (0.30, 15.2), (0.40, 14.9), (0.45, 14.7),
             (0.50, 14.6), (0.60, 14.4), (0.70, 14.2), (0.80, 13.8), (0.90, 13.3), (1.00, 12.8)]


def frame(*data):
    return bytes(data) + bytes([-sum(data) & 0xFF])


def extract(buf, table):
    """Payload of the first complete, checksum-valid `02 LEN 71 table` frame, else None."""
    for i in range(len(buf) - 4):
        if buf[i] == 0x02 and buf[i + 2] == 0x71 and buf[i + 3] == table:
            f = buf[i:i + buf[i + 1]]
            if len(f) == buf[i + 1] >= 5 and sum(f) & 0xFF == 0:
                return bytes(f[4:-1])
    return None


def decode17(p):
    if len(p) < 14:
        return {}
    return {
        "RPM": p[0] << 8 | p[1],
        "TPS %": min(p[3] / 2.0, 100.0),
        "ECT °C": p[5] - 40,
        "INJ ms": (p[11] << 8 | p[12]) / 200.0,
        "IGN °": None if p[13] == 0xFF else p[13] * 0.5 - 64,
        "BATT V": p[10] * 0.1,
    }


def afr(volt):
    if volt <= AFR_TABLE[0][0]:
        return AFR_TABLE[0][1]
    for (v0, a0), (v1, a1) in zip(AFR_TABLE, AFR_TABLE[1:]):
        if volt <= v1:
            return a0 + (a1 - a0) * (volt - v0) / (v1 - v0)
    return max(10.0, 12.8 - 5.0 * (volt - 1.0))


class Ecu:
    def __init__(self, port):
        self.port = port  # an open serial.Serial, 10400 8N1, short timeout

    def _send(self, data, done, timeout=0.5):
        """Write, then collect bytes (our own echo included) until done(buf) or timeout."""
        self.port.reset_input_buffer()
        self.port.write(data)
        buf, end = bytearray(), time.monotonic() + timeout
        while time.monotonic() < end:
            buf += self.port.read(self.port.in_waiting or 1)
            if done(buf):
                break
        return buf

    def wake(self):
        self.port.break_condition = True
        time.sleep(0.070)
        self.port.break_condition = False
        time.sleep(0.120)
        self._send(bytes([0xFE, 0x04, 0x72, 0x8C]), lambda b: len(b) >= 8, 0.15)
        time.sleep(0.005)
        self._send(frame(0x72, 0x05, 0x00, 0xF0), lambda b: len(b) >= 9, 0.15)
        time.sleep(0.005)

    def table(self, tid):
        buf = self._send(frame(0x72, 0x05, 0x71, tid), lambda b: extract(b, tid) is not None)
        return extract(buf, tid)

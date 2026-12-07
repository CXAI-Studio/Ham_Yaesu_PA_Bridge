# -*- coding: utf-8 -*-
"""
传输层：真实串口 与 内存模拟串口（同一接口，便于无硬件自测）。

真实串口用 pyserial；模拟串口用一对内存缓冲，把"功放 <-> 桥 <-> 电台"
的完整链路在单进程里跑通，用于演示与回归测试。
"""

import threading
import time
from collections import deque

try:
    import serial
    from serial.tools import list_ports as _lp
    HAVE_SERIAL = True
except Exception:                                    # pragma: no cover
    HAVE_SERIAL = False


# ---------------------------------------------------------------- 端口枚举
def list_com_ports():
    """返回 [(device, 描述), ...]，按设备名排序。"""
    if not HAVE_SERIAL:
        return []
    out = []
    for p in _lp.comports():
        desc = p.description or ""
        if p.hwid and p.hwid != "n/a":
            desc = f"{desc} [{p.hwid}]" if desc else p.hwid
        out.append((p.device, desc))
    return sorted(out, key=lambda t: t[0])


# ---------------------------------------------------------------- 接口
class Link:
    """串口抽象。read() 非阻塞，返回 bytes（可能为空）。"""
    name = "?"
    is_mock = False

    def open(self): ...
    def close(self): ...
    def write(self, data: bytes): ...
    def read(self, maxlen: int = 4096) -> bytes: ...
    def is_open(self) -> bool: return False


class SerialLink(Link):
    def __init__(self, port, baud=4800, stopbits=1, rtscts=False,
                 bytesize=8, parity="N", name=None):
        self.port = port
        self.baud = baud
        self.stopbits = stopbits
        self.rtscts = rtscts
        self.bytesize = bytesize
        self.parity = parity
        self.name = name or f"{port}@{baud}"
        self._s = None
        self._wlock = threading.Lock()

    def is_open(self):
        return self._s is not None and self._s.is_open

    def open(self):
        if not HAVE_SERIAL:
            raise RuntimeError("未安装 pyserial：请执行 pip install pyserial")
        self._s = serial.Serial(
            port=self.port,
            baudrate=self.baud,
            bytesize=self.bytesize,
            parity=self.parity,
            stopbits=self.stopbits,
            timeout=0.05,
            write_timeout=1.0,
            rtscts=self.rtscts,
            xonxoff=False,
        )
        try:
            self._s.reset_input_buffer()
        except Exception:
            pass
        return self

    def close(self):
        s, self._s = self._s, None
        if s is not None:
            try:
                s.close()
            except Exception:
                pass

    def write(self, data: bytes):
        with self._wlock:
            s = self._s
            if s is None:
                return
            s.write(data)
            s.flush()

    def read(self, maxlen=4096) -> bytes:
        s = self._s
        if s is None:
            return b""
        try:
            n = s.in_waiting
        except Exception:
            n = 0
        if n:
            return s.read(min(n, maxlen))
        return s.read(1)          # timeout=50ms，避免忙等


class MockLink(Link):
    """
    内存串口。write() 的数据进入对端可读缓冲；read() 取本端缓冲。
    两个 MockLink 用 connect() 互连，即模拟一根串口线。
    """
    is_mock = True

    def __init__(self, name="MOCK"):
        self.name = name
        self._rx = deque()
        self._rx_len = 0
        self._opened = False
        self._lock = threading.Lock()
        self._cv = threading.Condition(self._lock)
        self.peer = None

    def connect(self, other: "MockLink"):
        self.peer = other
        other.peer = self

    def is_open(self):
        return self._opened

    def open(self):
        self._opened = True
        return self

    def close(self):
        self._opened = False

    def write(self, data: bytes):
        p = self.peer
        if p is None or not p._opened:
            return
        with p._cv:
            p._rx.append(bytes(data))
            p._rx_len += len(data)
            p._cv.notify_all()

    def read(self, maxlen=4096) -> bytes:
        with self._cv:
            if not self._rx:
                self._cv.wait(0.02)
            if not self._rx:
                return b""
            out = bytearray()
            while self._rx and len(out) < maxlen:
                chunk = self._rx.popleft()
                take = chunk[: maxlen - len(out)]
                out += take
                if len(chunk) > len(take):
                    self._rx.appendleft(chunk[len(take):])
            self._rx_len -= len(out)
            return bytes(out)


def make_mock_pair(name_a="MOCK-A", name_b="MOCK-B"):
    a, b = MockLink(name_a), MockLink(name_b)
    a.connect(b)
    a.open(), b.open()
    return a, b

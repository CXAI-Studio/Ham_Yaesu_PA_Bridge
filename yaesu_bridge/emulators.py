# -*- coding: utf-8 -*-
"""
模拟设备：用于无硬件时的端到端演练与回归测试。

RadioEmulator   扮演 FTDX101MP（说 101 方言，被动应答）
AmpEmulator     扮演只懂 FTDX9000 方言的功放（主动轮询并校验应答格式）
"""

import threading
import time
from typing import List, Optional

from .protocol import split_frames


class RadioEmulator:
    """极简 FTDX101MP 仿真：只实现功放常用的那些命令。"""

    def __init__(self, link, model="FTDX101MP"):
        self.link = link
        self.model = model
        self.freq = 14_250_000
        self.mode = 0x2          # USB
        self.tx = 0
        self.ch = 1
        self.clar = 0
        self.shift = 0
        self.meter = {"6": 120, "1": 88, "5": 100}
        self.sq = 20
        self.pc = 100
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)
        self.log: List[str] = []

    def start(self):
        self._t.start()
        return self

    def stop(self):
        self._stop.set()

    # -------------------------------------------------- 帧构造
    def _state(self, op: str) -> str:
        # IF/MR 应答（101 方言，28 字节）：
        # op(2) ch(3) freq(9) clar(5) rx tx mode p7 p8(共5) P9(2) shift(1) ';'
        s = (f"{op}{self.ch:03d}{self.freq:09d}+0000"
             f"00{self.mode:X}00"
             f"00{self.shift};")
        assert len(s) == 28, (len(s), s)
        return s

    def _answer(self, f: str) -> Optional[str]:
        op = f[:2].upper()
        body = f[:-1]
        n = len(f)
        if op in ("FA", "FB"):
            if n == 3:
                return f"{op}{self.freq:09d};"
            if n == 12:
                self.freq = int(body[2:11])
                return None
        if op == "MD":
            if n == 4:
                return f"MD{body[2]}{self.mode:X};"
            if n == 5:
                self.mode = int(body[3], 16)
                return None
        if op == "TX":
            if n == 3:
                return f"TX{self.tx};"
            if n == 4:
                self.tx = int(body[2])
                return None
        if op == "ID" and n == 3:
            return "ID0682;" if self.model.endswith("MP") else "ID0681;"
        if op == "IF" and n == 3:
            return self._state("IF")
        if op == "MR" and n == 6:
            self.ch = int(body[2:5])
            return self._state("MR")
        if op == "RM" and n == 4:
            k = body[2]
            v = self.meter.get(k, 100)
            return f"RM{k}{v:03d}{v:03d};"
        if op == "FR" and n == 3:
            return "FR00;"
        if op == "SH" and n == 4:
            return f"SH{body[2]}000;"
        if op == "SQ" and n == 4:
            return f"SQ{body[2]}{self.sq:03d};"
        if op == "PC" and n == 3:
            return f"PC{self.pc:03d};"
        if op == "SM" and n == 4:
            return f"SM{body[2]}100;"
        if op == "IS" and n == 4:
            return f"IS{body[2]}0+0000;"
        if op == "AI":
            return "AI0;"
        return "?;"

    def _run(self):
        buf = ""
        while not self._stop.is_set():
            try:
                data = self.link.read()
                if not data:
                    continue
                buf += data.decode("ascii", "replace")
                frames, buf = split_frames(buf)
                for f in frames:
                    self.log.append(f)
                    ans = self._answer(f)
                    if ans:
                        self.link.write(ans.encode("ascii"))
            except Exception:
                time.sleep(0.05)


class AmpEmulator:
    """
    扮演功放：按 FTDX9000 方言轮询，并校验应答帧长。
    校验项直接来自官方文档：FA 应答 11 字节、IF 27、RM 7、MD 5 …
    """

    # 9000 方言的应答帧长（来自官方 CAT 手册）
    #   ID0101;=7  RM09 120;=8  FA14250000;=11  IF…=27  MD02;=5  TX0;=4  SQ0020;=7
    EXPECT = {"FA": 11, "IF": 27, "MD": 5, "TX": 4, "ID": 7, "RM": 8, "SQ": 7}

    def __init__(self, link, interval=0.05):
        self.link = link
        self.interval = interval
        self.answers: List[str] = []
        self.errors: List[str] = []
        self.sent: List[str] = []
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)
        self._seq = 0

    def start(self):
        self._t.start()
        return self

    def stop(self):
        self._stop.set()

    def send(self, frame: str):
        self.sent.append(frame)
        self.link.write(frame.encode("ascii"))

    def _run(self):
        plan = ["ID;", "FA;", "MD0;", "IF;", "TX;", "RM09;", "SQ0;"]
        buf = ""
        while not self._stop.is_set():
            if self._seq < len(plan):
                self.send(plan[self._seq])
                self._seq += 1
                deadline = time.time() + 1.5
                while time.time() < deadline:
                    data = self.link.read()
                    if data:
                        buf += data.decode("ascii", "replace")
                    frames, buf = split_frames(buf)
                    for f in frames:
                        self.answers.append(f)
                    if frames:
                        break
                else:
                    self.errors.append(f"无应答：{plan[self._seq - 1]}")
            else:
                # 轮询完成，做一次"设置 -> 回读"验证
                if self._seq == len(plan):
                    self.send("FA14255000;")
                    time.sleep(0.05)
                    self.send("FA;")
                    self._seq += 1
                    deadline = time.time() + 1.5
                    while time.time() < deadline:
                        data = self.link.read()
                        if data:
                            buf += data.decode("ascii", "replace")
                        frames, buf = split_frames(buf)
                        for f in frames:
                            self.answers.append(f)
                        if any(x.startswith("FA") for x in frames):
                            break
                time.sleep(self.interval)

    def check(self) -> List[str]:
        """按 9000 方言校验应答帧长。"""
        problems = []
        for a in self.answers:
            if a == "?;":
                problems.append("收到 '?;'（命令被拒）")
                continue
            want = self.EXPECT.get(a[:2])
            if want and len(a) != want:
                problems.append(f"{a!r} 长度 {len(a)}，9000 方言应为 {want}")
        return problems

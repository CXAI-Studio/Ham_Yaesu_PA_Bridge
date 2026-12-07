# -*- coding: utf-8 -*-
"""
接驳运行时。

        ┌────────────┐   A 侧(FTDX9000 方言)  ┌──────────┐  B 侧(FTDX101 方言)  ┌────────────┐
        │ 功放 / 上位机 │ ───────────────────▶ │  本程序   │ ───────────────────▶ │ FTDX101MP  │
        │  (CAT 主机)  │ ◀─────────────────── │  桥接器   │ ◀─────────────────── │  (CAT 从机) │
        └────────────┘                        └──────────┘                      └────────────┘

关键设计
--------
* **转换在完整帧上做**（以 ';' 为界），不做字节流替换。
* **电台侧是"单事务"客户端**：同一时刻只有一个请求在等应答，用锁串行化，
  避免"应答与请求配错对象"（这是同类工具最常见的隐形 bug）。
* **功放侧是"从机"**：收到的每帧按读/写分类，读命令必须给出应答，绝不让功放空等。
* **AI 模拟**：FTDX101 的 RS-232C 不支持 AI，本程序自己轮询并只在数值变化时推送，
  让只吃 AI 的功放也能工作。
* **任何异常都不许让线程死掉**：串口掉了就自动重连，解析失败就记日志。
"""

import threading
import time
from dataclasses import dataclass, field
from typing import Optional, Callable, Dict, List

from .protocol import TERM, Converter, Result, split_frames, expects_answer
from .transport import Link


@dataclass
class LogEvent:
    kind: str                 # "to_radio" / "to_amp" / "info" / "warn" / "error" / "local"
    amp: str = ""             # 功放侧看到的帧
    radio: str = ""           # 电台侧看到的帧
    note: str = ""
    ts: float = field(default_factory=time.time)


class _TxQueue:
    """每侧一个写线程，避免串口写阻塞影响读线程。"""

    def __init__(self, link: Link, on_error):
        self.link = link
        self.on_error = on_error
        self._q: List[bytes] = []
        self._cv = threading.Condition()
        self._stop = False
        self._t = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._t.start()

    def stop(self):
        with self._cv:
            self._stop = True
            self._cv.notify_all()

    def put(self, data: bytes):
        with self._cv:
            self._q.append(data)
            self._cv.notify()

    def _run(self):
        while True:
            with self._cv:
                while not self._q and not self._stop:
                    self._cv.wait(0.2)
                if self._stop:
                    return
                data = self._q.pop(0)
            try:
                self.link.write(data)
            except Exception as e:
                self.on_error(f"写串口失败({self.link.name})：{e}")


SELECTOR_READ_OPS = {"MD", "SH", "IS", "SQ", "AG", "MG", "PL",
                    "ML", "SM", "FT", "CT", "PR", "RA"}


class Bridge:
    def __init__(self, amp_link: Link, radio_link: Link,
                 model: str = "FTDX101MP", id_reply: str = "0101",
                 radio_timeout_ms: int = 400, ai_period_ms: int = 300,
                 auto_reconnect: bool = True,
                 on_log: Optional[Callable[[LogEvent], None]] = None,
                 on_state: Optional[Callable[[dict], None]] = None):
        self.amp_link = amp_link
        self.radio_link = radio_link
        self.model = model
        self.id_reply = id_reply
        self.radio_timeout = max(50, radio_timeout_ms) / 1000.0
        self.ai_period = max(100, ai_period_ms) / 1000.0
        self.auto_reconnect = auto_reconnect
        self.conv = Converter(radio_model=model, id_reply=id_reply)
        self.on_log = on_log or (lambda ev: None)
        self.on_state = on_state or (lambda st: None)

        # 运行控制
        self._running = False
        self._threads: List[threading.Thread] = []
        self._stop_evt = threading.Event()

        # 电台侧事务
        self._radio_lock = threading.Lock()
        self._read_form: dict = {}       # opcode -> "param" / "bare"，记录该机型吃哪种读帧
        self._wait_op: Optional[str] = None
        self._wait_evt: Optional[threading.Event] = None
        self._wait_buf: List[str] = []

        # AI 模拟
        self.ai_enabled = False
        self._ai_last: Dict[str, str] = {}

        # 统计
        self.stats = {
            "amp_in": 0, "amp_out": 0, "radio_in": 0, "radio_out": 0,
            "translated": 0, "dropped": 0, "timeout": 0, "error": 0,
            "freq": None, "mode": None, "tx": None,
            "amp_freq": None, "amp_mode": None, "amp_tx": None,
            "amp_raw": "", "amp_ts": 0.0,
            "radio_freq": None, "radio_mode": None, "radio_tx": None,
            "radio_raw": "", "radio_ts": 0.0,
            "fallback": 0,
        }

    # ------------------------------------------------------------ 生命周期
    def start(self):
        if self._running:
            return
        self._running = True
        self._stop_evt.clear()
        self._tx_amp = _TxQueue(self.amp_link, self._err)
        self._tx_radio = _TxQueue(self.radio_link, self._err)
        self._tx_amp.start()
        self._tx_radio.start()
        self._threads = [
            threading.Thread(target=self._reader, args=(self.amp_link, True), daemon=True),
            threading.Thread(target=self._reader, args=(self.radio_link, False), daemon=True),
            threading.Thread(target=self._ai_loop, daemon=True),
        ]
        for t in self._threads:
            t.start()
        self._log("info", note=f"接驳已启动：A(功放/9000 方言)={self.amp_link.name}"
                               f"  B(电台/101 方言)={self.radio_link.name}")

    def stop(self):
        if not self._running:
            return
        self._running = False
        self._stop_evt.set()
        for q in (getattr(self, "_tx_amp", None), getattr(self, "_tx_radio", None)):
            if q:
                q.stop()
        self.ai_enabled = False
        self._log("info", note="接驳已停止")

    @property
    def running(self):
        return self._running

    def inject_amp_frame(self, frame: str):
        """调试用：把一帧当作功放发来的，走完整转换链路。"""
        if not frame.endswith(";"):
            frame += ";"
        self._on_amp_frame(frame)

    # ------------------------------------------------------------ 日志
    def _log(self, kind, amp="", radio="", note=""):
        try:
            self.on_log(LogEvent(kind=kind, amp=amp, radio=radio, note=note))
        except Exception:
            pass

    def _err(self, msg):
        self.stats["error"] += 1
        self._log("error", note=msg)
        self._push_state()

    def _push_state(self):
        try:
            self.on_state(dict(self.stats))
        except Exception:
            pass

    # ------------------------------------------------------------ 读线程
    def _reader(self, link: Link, is_amp: bool):
        buf = ""
        while self._running and not self._stop_evt.is_set():
            try:
                if not link.is_open():
                    if not self.auto_reconnect:
                        time.sleep(0.2)
                        continue
                    time.sleep(1.0)
                    try:
                        link.open()
                        self._log("info", note=f"{link.name} 已重新打开")
                    except Exception:
                        continue
                data = link.read()
                if not data:
                    continue
                buf += data.decode("ascii", "replace")
                frames, buf = split_frames(buf)
                if len(buf) > 256:                 # 长时间没有 ';'：多半波特率/线序不对
                    self._log("warn", note=f"{link.name} 收到无终止符的长数据，已清空缓冲")
                    buf = ""
                for f in frames:
                    if is_amp:
                        self._on_amp_frame(f)
                    else:
                        self._on_radio_frame(f)
            except Exception as e:
                self._err(f"读串口异常({link.name})：{e}")
                try:
                    link.close()
                except Exception:
                    pass
                time.sleep(0.5)

    # ------------------------------------------------------------ 功放 -> 电台
    def _on_amp_frame(self, frame: str):
        self.stats["amp_in"] += 1
        self._observe(frame, "amp")
        op = frame[:2].upper()

        # 1) AI：101 的 RS-232C 没有 AI，由本程序模拟
        if op == "AI":
            on = frame[2:3] == "1"
            self.ai_enabled = on
            self._reply_amp(f"AI{'1' if on else '0'};", note=f"AI 模拟{'开' if on else '关'}")
            self._log("local", amp=frame, note="AI 由桥接器模拟（101 串口不支持 AI）")
            return

        # 2) PS：101 的串口不支持开关机
        if op == "PS":
            if len(frame) == 3:                    # PS; 读状态
                self._reply_amp("PS1;", note="本地应答：电台在线")
            self._log("local", amp=frame, note="101 串口不支持 PS，本地处理")
            return

        # 3) 交给转换器
        res: Result = self.conv.to_radio(frame)
        if res.local:
            self._reply_amp(res.local, note="本地应答")
            self._log("local", amp=frame, radio=res.local, note=res.note or "本地应答")
            return
        if res.drop or not res.frames:
            self.stats["dropped"] += 1
            if expects_answer(frame, "9000"):
                self._reply_amp("?;", note="该命令 101 无法执行")
            self._log("warn", amp=frame, note=res.note or "已丢弃")
            return

        for rf in res.frames:
            self.stats["translated"] += 1
            self._log("to_radio", amp=frame, radio=rf, note=res.note)
            radio_key = getattr(self.conv.radio, "key", "101")
            if expects_answer(rf, radio_key):
                ans = self._radio_request(rf)      # 发送在 _radio_request 内完成
                if ans is None:
                    self.stats["timeout"] += 1
                    self._reply_amp("?;", note="电台无应答/超时")
                    self._log("warn", amp=frame, radio=rf, note="电台超时无应答，已向功放回 ?;")
                    continue
                back: Result = self.conv.to_amp(ans)
                if back.local:
                    self._reply_amp(back.local, note="本地/合成应答")
                for af in back.frames:
                    self._reply_amp(af)
                self._log("to_amp", amp=(back.frames[0] if back.frames else back.local),
                          radio=ans, note=back.note)
            else:                                   # 设置命令：发完即走，不等应答
                self._send_radio(rf)

    # ------------------------------------------------------------ 电台 -> 功放
    def _on_radio_frame(self, frame: str):
        self.stats["radio_in"] += 1
        self._observe(frame, "radio")
        op = frame[:2].upper()
        # 是否为某个等待中的请求
        # `?;` 是"我不认这条命令"的应答，属于刚发出去的那条，必须交回等待者
        if self._wait_evt is not None and (self._wait_op == op or frame == "?;"):
            self._wait_buf.append(frame)
            self._wait_evt.set()
            return
        # 没有等待者的帧：一定是电台对我们先前所发命令的应答（或 AI 上报）。
        # 一律转给功放 —— 宁可多转一帧，也不要让功放等不到应答而报错。
        back = self.conv.to_amp(frame)
        if back.local:
            self._reply_amp(back.local, note="合成应答")
        for af in back.frames:
            self._reply_amp(af)
        if back.frames or back.local:
            self._log("to_amp", amp=(back.frames[0] if back.frames else back.local),
                      radio=frame, note="异步应答")
        else:
            self._log("info", radio=frame, note="电台帧无 9000 对应，已忽略")

    # ------------------------------------------------------------ 电台事务
    def _send_radio(self, frame: str):
        self._observe(frame, "radio")
        data = frame.encode("ascii", "replace")
        self._tx_radio.put(data)
        self.stats["radio_out"] += 1

    def _txn(self, frame: str) -> Optional[str]:
        """发一帧并等它的应答。串行化，保证不会把应答配错对象。"""
        if not self._radio_lock.acquire(timeout=self.radio_timeout * 3):
            return None
        try:
            evt = threading.Event()
            self._wait_op = frame[:2].upper()
            self._wait_evt = evt
            self._wait_buf = []
            self._send_radio(frame)
            if not evt.wait(self.radio_timeout):
                return None
            return self._wait_buf[0] if self._wait_buf else None
        finally:
            self._wait_op = None
            self._wait_evt = None
            self._wait_buf = []
            self._radio_lock.release()

    def _radio_request(self, frame: str) -> Optional[str]:
        """
        发读命令并取应答；若机型不认这种读帧形式，自动退到裸帧重试。

        这是一处被闭环测试逼出来的兼容层：FTDX9000 读电平要 `SQ0;`，
        而 FTDX10/FT-710 手册写的是 `SQ;`，多带一个 0 对方会回 `?;`。
        """
        op = frame[:2].upper()
        # 方言表声明了"这台机器的读是裸帧"，或已经学到过，就直接用裸帧
        wants_bare = (op in getattr(self.conv.radio, "bare_reads", ())
                      or self._read_form.get(op) == "bare")
        if wants_bare and len(frame) == 4 and frame[2] != TERM:
            frame = op + TERM

        ans = self._txn(frame)
        if ans and ans != "?;":
            if len(frame) == 4:
                self._read_form.setdefault(op, "param")
            return ans

        # 带选择符失败 -> 用裸帧再试一次
        if len(frame) == 4 and frame[2] != TERM and op in SELECTOR_READ_OPS:
            bare = op + TERM
            ans2 = self._txn(bare)
            if ans2 and ans2 != "?;":
                self._read_form[op] = "bare"
                self.stats["fallback"] = self.stats.get("fallback", 0) + 1
                self._log("warn", radio=bare,
                          note=f"该机型读 {op} 要用裸帧，已自动切换")
                return ans2
        return ans

    def _reply_amp(self, frame: str, note: str = ""):
        self._observe(frame, "amp")
        if not frame:
            return
        self._tx_amp.put(frame.encode("ascii", "replace"))
        self.stats["amp_out"] += 1

    # ------------------------------------------------------------ AI 模拟
    def _ai_loop(self):
        """AI 开启时轮询电台，仅在内容变化时向功放推送（模拟广播）。"""
        while self._running and not self._stop_evt.is_set():
            if not self.ai_enabled:
                time.sleep(0.1)
                continue
            for probe in ("FA;", "MD;", "TX;"):
                if not self._running or not self.ai_enabled:
                    break
                if not self._radio_lock.acquire(blocking=False):
                    break                      # 功放正在用电路，让他优先
                try:
                    evt = threading.Event()
                    self._wait_op = probe[:2]
                    self._wait_evt = evt
                    self._wait_buf = []
                    self._send_radio(probe)
                    got = evt.wait(self.radio_timeout)
                    ans = self._wait_buf[0] if (got and self._wait_buf) else None
                finally:
                    self._wait_op = None
                    self._wait_evt = None
                    self._wait_buf = []
                    self._radio_lock.release()
                if not ans:
                    continue
                if self._ai_last.get(ans[:2]) == ans:
                    continue                   # 没变化，不推
                self._ai_last[ans[:2]] = ans
                back = self.conv.to_amp(ans)
                for af in back.frames:
                    self._reply_amp(af)
                if back.frames:
                    self._log("to_amp", amp=back.frames[0], radio=ans, note="AI 推送")
            time.sleep(self.ai_period)

    def _observe(self, frame: str, side: str):
        """记录某一端看到的频率/模式/收发，供界面做两侧比对。

        side = "amp"（9000 方言那一端）或 "radio"（现代电台那一端）。
        只记带载荷的帧；读请求不改变状态。
        """
        st = self.conv.parse_state(frame)
        if not st:
            return
        changed = False
        for k, v in st.items():
            key = f"{side}_{k}"
            if self.stats.get(key) != v:
                self.stats[key] = v
                changed = True
        if changed:
            self.stats[f"{side}_ts"] = time.time()
            if side == "radio":          # 旧字段保持可用
                for k in ("freq", "mode", "tx"):
                    if k in st:
                        self.stats[k] = st[k]
            self._push_state()

    def _update_display(self, radio_frame: str):
        """从电台侧应答里提取状态，供 UI 显示。"""
        try:
            if radio_frame.startswith("FA") and len(radio_frame) == 12:
                self.stats["freq"] = int(radio_frame[2:11])
            elif radio_frame.startswith("MD") and len(radio_frame) == 5:
                self.stats["mode"] = radio_frame[3]
            elif radio_frame.startswith("TX") and len(radio_frame) == 4:
                self.stats["tx"] = radio_frame[2]
            self._push_state()
        except Exception:
            pass

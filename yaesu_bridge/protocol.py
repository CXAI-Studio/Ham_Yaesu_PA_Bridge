# -*- coding: utf-8 -*-
"""
协议转换引擎：Yaesu FTDX9000 方言  <->  现代机型方言（FTDX101 / FTX-1 / FTDX10 / FT-710）

设计原则
--------
1. **逐帧转换**，不做字节流替换：所有命令以 ';' 为界，转换发生在完整帧上。
2. **按 opcode 分派**：只有确实同构的命令才直通；位宽/量纲/语义不同的命令逐个写转换器。
3. **看不懂的直通 + 留痕**：未知 opcode 原样透传并记一条警告，绝不静默丢弃（否则功放会以为电台死了）。
4. **不臆测**：无法表达的字段（如 9000 的 CTCSS tone 号、101 的 IDD 表头）填 0 并记录，不编造。

依据文档
--------
FTDX9000 : CAT Operation Reference Book, EH010H121 (c)2008
FTDX101  : CAT Operation Reference Manual, 2308-L (c)2023
FT-710   : CAT Operation Reference Manual, 2212-B
FTDX10   : CAT Operation Reference Manual, 2103-C
FTX-1    : CAT Operation Reference Manual, 2508-C

机型差异不写在这里，写在 dialects.py 里；本文件只负责"按方言表办事"。
"""

from dataclasses import dataclass, field
from typing import Optional, List

from .dialects import (AMP, RADIOS, Dialect, resolve, is_known,
                       mode_to_name, mode_to_code, mem_to, MODE_NAMES_101)

TERM = ";"
HEX = "0123456789ABCDEF"

# ---------------------------------------------------------------- 状态帧布局
# IF / MR(应答) / MW(设置) 三条命令在两机上字段顺序完全一致，仅两处不同：
#   频率 8 位 vs 9 位；P9 语义（9000 = CTCSS tone 号 2 位；101 = 固定 "00"）
STATE_OPS = ("IF", "MR", "MW")

# 9000 记忆信道 100..117 <-> 101 的 P1L..P9U
_PMS_9000_TO_101 = {100 + 2 * i: f"P{i + 1}L" for i in range(9)}
_PMS_9000_TO_101.update({101 + 2 * i: f"P{i + 1}U" for i in range(9)})
_PMS_101_TO_9000 = {v: k for k, v in _PMS_9000_TO_101.items()}

# 模式码：两机都用 1 位十六进制字符
MODE_9000_TO_101 = {
    0x1: 0x1, 0x2: 0x2,
    0x3: 0x3,   # CW   -> CW-U
    0x4: 0x4, 0x5: 0x5, 0x6: 0x6,
    0x7: 0x7,   # CW-R -> CW-L
    0x8: 0x8, 0x9: 0x9, 0xA: 0xA, 0xB: 0xB, 0xC: 0xC,
}
MODE_101_TO_9000 = {
    0x1: 0x1, 0x2: 0x2, 0x3: 0x3, 0x4: 0x4, 0x5: 0x5, 0x6: 0x6,
    0x7: 0x7, 0x8: 0x8, 0x9: 0x9, 0xA: 0xA, 0xB: 0xB, 0xC: 0xC,
    0xD: 0x5,   # AM-N   -> AM（9000 无 AM-N）
    0xE: 0x8,   # PSK    -> PKT-L（9000 无 PSK）
    0xF: 0xA,   # DATA-FM-N -> PKT-FM
}

# 用于界面显示的模式名（101 方言）
MODE_NAMES_101 = {
    0x1: "LSB", 0x2: "USB", 0x3: "CW-U", 0x4: "FM", 0x5: "AM",
    0x6: "RTTY-L", 0x7: "CW-L", 0x8: "DATA-L", 0x9: "RTTY-U",
    0xA: "DATA-FM", 0xB: "FM-N", 0xC: "DATA-U", 0xD: "AM-N",
    0xE: "PSK", 0xF: "DATA-FM-N",
}

# 表头索引：9000 两位数 <-> 101 一位数
RM_9000_TO_101 = {"04": 1, "05": 2, "06": 3, "07": 4, "08": 5, "09": 6, "11": 8, "14": 9}
RM_101_TO_9000 = {v: k for k, v in RM_9000_TO_101.items()}

# 9000 有、101 没有的命令（用于给出"未实现"而不是"直通导致电台报错"）
ONLY_9000 = {"AL", "CA", "CM", "DP", "DS", "EK", "FK", "KC", "MK", "RO", "TS", "VF", "CH"}

# 裸帧（opcode + ';'）但**不产生应答**的动作类命令
NO_ANSWER_ACTIONS = {
    "AB", "BA", "AM", "MA", "BM", "MB", "QS", "QI", "QR", "RC", "RD", "RU",
    "UP", "DN", "BD", "BU", "ED", "EU", "EK", "MK", "CH", "KY", "SV", "VM",
    "ZI", "EM", "EN", "VM", "AC",
}

# 结构完全一致、可安全直通的动作/读写命令（两侧字段数与位宽相同）
PASSTHROUGH = {
    "AG", "RG", "SM", "NB", "NR", "NL", "PA", "OS", "CT", "CN", "RT", "XT",
    "VX", "VG", "VD", "KS", "KP", "KR", "SC", "SD", "NA", "CO", "RA", "AC",
    "AN", "FT", "FS", "LK", "MX", "BY", "UL", "OI", "RI", "RS", "MC", "BS",
    "VM", "BP", "TX", "PL",
}


# ---------------------------------------------------------------- 读命令帧长表
# 关键问题：一帧发出后电台会不会回话？猜错两个方向后果不同：
#   把"设置"误判成"读"  -> 白等一个超时，还向功放多发一个 '?;'（有害）
#   把"读"误判成"设置"  -> 只是不等，电台的应答仍会被转给功放（无害）
# 因此这里只收录**文档确认**的读命令，未收录的一律当设置处理。
# 键 = opcode，值 = 该命令"读形态"的完整帧长（含 ';'）。
_READ_LEN_COMMON = {
    "FA": 3, "FB": 3, "IF": 3, "OI": 3, "ID": 3, "AI": 3, "PS": 3,
    "TX": 3, "FR": 3, "FT": 3, "SC": 3, "SD": 3, "MC": 3,
    "VX": 3, "VG": 3, "VD": 3, "BY": 3, "UL": 3, "RI": 3, "RS": 3, "PC": 3,
    "MD": 4, "SH": 4, "IS": 4, "AN": 4,
    "SQ": 4, "AG": 4, "RG": 4, "MG": 4, "PL": 4, "SM": 4, "ML": 4,
    "NB": 4, "NR": 4, "NL": 4, "NA": 4, "CO": 4, "RA": 4, "PA": 4,
    "OS": 4, "CT": 4, "CN": 4, "RT": 4, "XT": 4, "BP": 4, "LK": 4,
    "KP": 4, "KR": 4,
    "MR": 6,
    "EX": 6,
}
# RM：9000 是 "RM II ;"（5 字节），101 是 "RM N ;"（4 字节）
# MR 读请求长度随「信道字段宽度」变化：2 + mem_len + 1
# PL 在所有机型上都是 "PL;"（3 字节，无选择符）
# MG：9000 是 "MG0;"（4 字节），现代机型是 "MG;"（3 字节）
_READ_LEN = {
    "9000": dict(_READ_LEN_COMMON, RM=5, MR=6, MG=4, PL=3),
    "101": dict(_READ_LEN_COMMON, RM=4, MR=6, MG=3, PL=3),
    "710": dict(_READ_LEN_COMMON, RM=4, MR=6, MG=3, PL=3),
    "10": dict(_READ_LEN_COMMON, RM=4, MR=6, MG=3, PL=3),
    "ftx1": dict(_READ_LEN_COMMON, RM=4, MR=8, MG=3, PL=3),   # FTX-1 信道字段 5 字符
}


def expects_answer(frame: str, dialect: str = "101") -> bool:
    """该帧发出后是否应当收到应答。dialect: "9000"（功放侧）或 "101"（电台侧）。"""
    table = _READ_LEN.get(dialect, _READ_LEN["101"])
    return table.get(frame[:2].upper()) == len(frame)


@dataclass
class Result:
    """
    一次转换的结果。
      frames —— 需要发往**对侧设备**的帧（可能为空）
      local  —— 不需要询问电台、由桥接器直接回给功放的帧
      drop   —— 该帧无法/无须转发
    """
    frames: List[str] = field(default_factory=list)
    note: str = ""
    drop: bool = False
    local: str = ""


def split_frames(buf: str) -> tuple:
    """把接收缓冲切成完整帧。返回 (完整帧列表, 剩余缓冲)。"""
    out, start = [], 0
    while True:
        i = buf.find(TERM, start)
        if i < 0:
            break
        out.append(buf[start:i + 1])
        start = i + 1
    return out, buf[start:]


def _num(s: str) -> Optional[int]:
    try:
        return int(s)
    except ValueError:
        return None


def clamp(v: int, lo: int, hi: int) -> int:
    return lo if v < lo else hi if v > hi else v


def scale(v: int, src_hi: int, dst_lo: int, dst_hi: int) -> int:
    """把 0..src_hi 的读数线性映射到 dst_lo..dst_hi。"""
    v = clamp(v, 0, src_hi)
    span = dst_hi - dst_lo
    return dst_lo + int(round(v * span / src_hi))


def unscale(v: int, dst_hi: int, src_lo: int, src_hi: int) -> int:
    """scale 的逆运算。"""
    v = clamp(v, src_lo, src_hi)
    return int(round((v - src_lo) * dst_hi / (src_hi - src_lo)))


class FreqMismatch(ValueError):
    """频率转换后数值发生变化——绝对不许发出去（会差 10 倍）。"""


def check_freq(src_hz: int, out_field: str) -> str:
    """
    运行时保险：把转换后的频率字段再解析回来，必须与源值逐 Hz 相等。
    这是针对"去掉末尾数字 / 右侧补零"这类 10 倍事故的最后一道闸。
    """
    try:
        back = int(out_field)
    except (TypeError, ValueError):
        raise FreqMismatch(f"频率字段无法解析：{out_field!r}")
    if back != src_hz:
        raise FreqMismatch(
            f"频率保值失败：{src_hz} Hz -> {out_field!r} = {back} Hz"
            f"（相差 {max(back, src_hz) / max(min(back, src_hz), 1):.1f} 倍），已拒绝发送")
    return out_field


class Converter:
    """
    方言转换器：功放侧固定为 FTDX9000，电台侧由 radio_model 决定。

    radio_model : "FTDX101MP" / "FTDX101D" / "FT-710" / "FTDX10" / "FTX-1"
    id_reply    : 向功放冒充的 FTDX9000 机型码，"0101"=D / "0102"=Contest / "0103"=MP
    """

    def __init__(self, radio_model: str = "FTDX101MP", id_reply: str = "0101"):
        self.radio_model = radio_model
        self.id_reply = id_reply
        self.amp: Dialect = AMP
        self.radio: Dialect = resolve(radio_model)
        self.warnings: List[str] = []
        if not is_known(radio_model):
            self._warn(f"机型 {radio_model} 未收录，按 {self.radio.name} 方言处理")
        self.pc_max = self.radio.pc_range[1]

    # ------------------------------------------------------------ 工具
    def _warn(self, msg: str):
        self.warnings.append(msg)
        if len(self.warnings) > 200:
            del self.warnings[:100]

    @staticmethod
    def opcode(frame: str) -> str:
        return frame[:2].upper()

    @staticmethod
    def is_bare(frame: str) -> bool:
        """是否是"只发 opcode 的读命令"（如 FA; / IF;）"""
        return len(frame) == 3 and frame[2] == TERM

    # ------------------------------------------------------------ 状态帧
    def _parse_state(self, frame: str, dlg: Dialect) -> Optional[dict]:
        """按方言解析 IF/MR 应答、MW 设置帧；长度不符一律返回 None，绝不硬解析。"""
        if len(frame) != dlg.if_len:
            return None
        b = frame[:-1]
        o = 2
        st = {}
        st["mem"] = b[o:o + dlg.mem_len]
        o += dlg.mem_len
        fs = b[o:o + dlg.freq_digits]
        o += dlg.freq_digits
        freq = _num(fs)
        if freq is None or len(fs) != dlg.freq_digits:
            return None
        st["freq"] = freq
        st["clar_sign"] = b[o]
        if st["clar_sign"] not in "+-":
            return None
        st["clar"] = clamp(_num(b[o + 1:o + 5]) or 0, 0, 9990)
        o += 5
        st["rx"], st["tx"], st["mode"], st["p7"], st["p8"] = b[o:o + 5]
        st["p9"] = b[o + 5:o + 7]
        st["shift"] = b[o + 7]
        if not st["mode"].isalnum():     # FTX-1 的模式码能到 J，不限于十六进制
            return None
        return st

    def parse_state(self, frame: str) -> Optional[dict]:
        """解析任意一端的状态帧，返回 freq / mode / tx 的增量。

        只认带载荷的帧（设置命令或应答）；`FA;` 这种只带操作码的读请求返回 None，
        免得把"我在问"误当成"我知道"。返回的 raw 是原始帧，供界面显示。
        """
        f = (frame or "").strip()
        if len(f) < 3 or not f.endswith(TERM):
            return None
        op = f[:2].upper()

        if op in ("IF", "MR", "MW"):
            for dlg in (self.radio, self.amp):
                st = self._parse_state(f, dlg)
                if st:
                    return {"freq": st["freq"], "mode": st["mode"],
                            "tx": st["tx"], "raw": f}
            return None

        if op == "FA":
            d = f[2:-1]
            if d.isdigit() and len(d) in (8, 9):
                return {"freq": int(d), "raw": f}
            return None

        if op == "MD":
            if len(f) == 5:                 # MD + P1 + mode
                return {"mode": f[3], "raw": f}
            if len(f) == 4:                 # MD + mode
                return {"mode": f[2], "raw": f}
            return None

        if op == "TX" and len(f) == 4:
            return {"tx": f[2], "raw": f}

        return None

    def _build_state(self, st: dict, dlg: Dialect, op: str) -> str:
        field = check_freq(st["freq"], f'{st["freq"]:0{dlg.freq_digits}d}')
        return (f'{op}{st["mem"]}{field}{st["clar_sign"]}{st["clar"]:04d}'
                f'{st["rx"]}{st["tx"]}{st["mode"]}{st["p7"]}{st["p8"]}'
                f'{st["p9"]}{st["shift"]}{TERM}')

    # ============================================================ 功放 -> 电台
    def to_radio(self, frame: str) -> Result:
        """把功放发来的 FTDX9000 方言帧，转换成电台方言帧。"""
        op = self.opcode(frame)
        try:
            # ---- 1) 本地处理，绝不打扰电台 ----
            if op == "ID":
                return Result(local=f"ID{self.id_reply}{TERM}",
                              note=f"ID 本地应答 {self.id_reply}")
            if op == "AI":
                # 不论电台是否支持，都由桥接器自己轮询实现，避免它主动推帧打乱时序
                v = frame[2:3] if not self.is_bare(frame) else "0"
                return Result(local=f"AI{v}{TERM}", note="AI 由桥接器模拟")
            if op == "PS":
                return Result(local="PS1;", note="PS 由桥接器本地应答")
            if op == "EX":
                return Result(drop=True, note="EX 菜单编号体系不同，已丢弃")

            # ---- 2) 表头索引两代不同，读请求本身就得改写 ----
            if op == "RM":
                return self._rm_up(frame)

            # ---- 3) 其余读请求（只带选择符）原样透传，差异只在应答里 ----
            if expects_answer(frame, self.amp.key):
                # 例外：MG/PL/PC 这类命令在新机型上是裸帧，多带一个选择符对方会回 "?;"
                if op in self.radio.bare_reads and len(frame) == 4:
                    return Result([f"{op}{TERM}"], note="读命令改为裸帧")
                return Result([frame], note="读请求透传")

            # ---- 4) 设置命令：按方言表转换 ----
            if op in ("FA", "FB"):
                return self._freq_up(frame, op)
            if op in STATE_OPS:
                return self._state_up(frame, op)
            if op == "MD":
                return self._mode_up(frame)
            if op == "FR":
                return self._fr_up(frame)
            if op == "SH":
                return self._sh_up(frame)
            if op == "IS":
                return self._is_up(frame)
            if op in ("SQ", "MG"):
                return self._level_up(frame, op)
            if op == "ML":
                return self._ml_up(frame)
            if op == "PC":
                return self._pc_up(frame)

            # ---- 5) 其余 ----
            if op in ONLY_9000:
                return Result(drop=True, note=f"{op} 在 {self.radio.name} 上无对应命令")
            if op in PASSTHROUGH:
                return Result([frame])
            self._warn(f"未知命令 {op} 已原样直通（9000→{self.radio.key}）")
            return Result([frame], note=f"{op} 未知，直通")
        except Exception as e:                      # 任何解析异常都不能让桥接死掉
            self._warn(f"{frame!r} 转换失败：{e}")
            return Result(drop=True, note=f"{op} 转换异常：{e}")

    def _freq_up(self, frame: str, op: str) -> Result:
        if self.is_bare(frame):
            return Result([frame])
        digits = frame[2:-1]
        hz = _num(digits)
        if hz is None or len(digits) != self.amp.freq_digits:
            return Result(drop=True,
                          note=f"{op} 频率位宽应为 {self.amp.freq_digits}，收到 {len(digits)}")
        field = check_freq(hz, f"{hz:0{self.radio.freq_digits}d}")
        return Result([f"{op}{field}{TERM}"],
                      note=f"频率 {self.amp.freq_digits}→{self.radio.freq_digits} 位")

    def _state_up(self, frame: str, op: str) -> Result:
        """IF/MR 读命令 与 MW 设置帧。"""
        if self.is_bare(frame):
            return Result([frame])
        body = frame[:-1]
        if op == "MR" and len(frame) == 2 + self.amp.mem_len + 1:
            ch = body[2:2 + self.amp.mem_len]
            ch_radio = mem_to(ch, self.amp, self.radio)
            return Result([f"MR{ch_radio}{TERM}"], note=f"MR 信道 {ch}→{ch_radio}")

        st = self._parse_state(frame, self.amp)
        if st is None:
            return Result(drop=True,
                          note=f"{op} 应为 {self.amp.if_len} 字节，实收 {len(frame)}")

        st["mem"] = mem_to(st["mem"], self.amp, self.radio)
        if st["p9"] != "00":
            self._warn(f"CTCSS tone 号 {st['p9']} 在 {self.radio.name} 上无法表达，已置 00")
            st["p9"] = "00"
        name = mode_to_name(self.amp, st["mode"])
        code = mode_to_code(self.radio, name) if name else None
        if code is None:
            return Result(drop=True, note=f"{op} 模式码 {st['mode']} 无法映射")
        if code != st["mode"]:
            self._warn(f"模式 {st['mode']}({name}) → {code}（对方无同名模式）")
        st["mode"] = code

        out = self._build_state(st, self.radio, op)
        if len(out) != self.radio.if_len:
            return Result(drop=True, note=f"{op} 生成帧长度异常 {len(out)}")
        return Result([out], note=f"状态帧 {self.amp.if_len}→{self.radio.if_len} 字节")

    def _mode_up(self, frame: str) -> Result:
        if self.is_bare(frame):
            return Result([frame])
        body = frame[:-1]
        if len(body) != 4:
            return Result(drop=True, note=f"MD 帧长异常 {len(body)}")
        p1, name = body[2], mode_to_name(self.amp, body[3])
        if name is None:
            return Result(drop=True, note=f"MD 模式码 {body[3]} 未知")
        code = mode_to_code(self.radio, name)
        if code is None:
            return Result(drop=True, note=f"{self.radio.name} 无 {name} 类模式")
        return Result([f"MD{p1}{code}{TERM}"], note=f"模式 {name} {body[3]}→{code}")

    def _rm_up(self, frame: str) -> Result:
        body = frame[:-1]
        if len(body) == 2:
            return Result([f"RM1{TERM}"])
        if len(body) != 2 + self.amp.rm_index_digits:
            return Result(drop=True, note=f"RM 读帧长异常 {len(body)}")
        idx = body[2:2 + self.amp.rm_index_digits]
        if self.radio.rm_index_digits == self.amp.rm_index_digits:
            return Result([frame])
        target = RM_9000_TO_101.get(idx)
        if target is None:
            self._warn(f"表头 {idx} 在 {self.radio.name} 上无对应")
            return Result(local=f"RM{idx}000{TERM}", note=f"表头 {idx} 无对应，回 000")
        return Result([f"RM{target}{TERM}"], note=f"表头 {idx}→{target}")

    def _fr_up(self, frame: str) -> Result:
        style = self.radio.fr_style
        if style == "none":
            return Result(drop=True, note=f"{self.radio.name} 无 FR 命令")
        if self.is_bare(frame):
            return Result([frame])
        body = frame[:-1]
        if len(body) != 3:
            return Result(drop=True, note=f"FR 帧长异常 {len(body)}")
        if style == "dual":       # FTX-1：00=Dual / 01=Single，语义与 9000 不完全对应
            table = {"0": "00", "1": "01", "2": "00", "3": "01"}
            note = "FR 单值→Dual/Single（语义近似）"
        else:                     # FTDX101 系：P1 收发 + P2 主副
            table = {"0": "01", "1": "11", "2": "00", "3": "10"}
            note = "FR 1 参→2 参"
        if body[2] not in table:
            return Result(drop=True, note=f"FR 取值 {body[2]} 非法")
        return Result([f"FR{table[body[2]]}{TERM}"], note=note)

    def _sh_up(self, frame: str) -> Result:
        if self.is_bare(frame):
            return Result([frame])
        body = frame[:-1]
        if len(body) != 5:
            return Result(drop=True, note=f"SH 帧长异常 {len(body)}")
        p1, v = body[2], _num(body[3:5])
        if v is None:
            return Result(drop=True, note="SH 数值非法")
        # 各机型带宽中心位置不同：9000 是 16，新一代是 00
        v2 = self.radio.sh_center if v == self.amp.sh_center else clamp(
            int(round((v - self.amp.sh_center) * self.radio.sh_max / self.amp.sh_max))
            + self.radio.sh_center, 0, self.radio.sh_max)
        return Result([f"SH{p1}0{v2:02d}{TERM}"], note=f"带宽位置 {v:02d}→{v2:02d}")

    def _is_up(self, frame: str) -> Result:
        if self.is_bare(frame):
            return Result([frame])
        body = frame[:-1]
        if len(body) != 2 + 1 + 1 + 4:
            return Result(drop=True, note=f"IS 帧长异常 {len(body)}")
        p1, sign, mag = body[2], body[3], _num(body[4:8])
        if mag is None or sign not in "+-":
            return Result(drop=True, note="IS 参数非法")
        mag = clamp(mag, 0, self.radio.is_max)
        mag = int(round(mag / 20.0)) * 20            # 新一代机型为 20 Hz 步进
        fixed = "0" if self.radio.is_fixed_slot else ""
        return Result([f"IS{p1}{fixed}{sign}{mag:04d}{TERM}"], note="IS 换算/对齐步进")

    def _level_up(self, frame: str, op: str) -> Result:
        if self.is_bare(frame):
            return Result([frame])
        body = frame[:-1]
        if len(body) != 6:
            return Result(drop=True, note=f"{op} 帧长异常 {len(body)}")
        p1, v = body[2], _num(body[3:6])
        if v is None:
            return Result(drop=True, note=f"{op} 数值非法")
        lo, hi = self.radio.mg_range if op == "MG" else self.radio.level_range
        val = f"{scale(v, 255, lo, hi):03d}"
        if op == "MG" and not self.radio.mg_has_p1:
            return Result([f"{op}{val}{TERM}"], note=f"刻度 255→{hi}（MG 无 P1 位）")
        return Result([f"{op}{p1}{val}{TERM}"], note=f"刻度 255→{hi}")

    def _ml_up(self, frame: str) -> Result:
        if self.is_bare(frame):
            return Result([frame])
        body = frame[:-1]
        if len(body) != 6:
            return Result(drop=True, note=f"ML 帧长异常 {len(body)}")
        p1, v = body[2], _num(body[3:6])
        if v is None:
            return Result(drop=True, note="ML 数值非法")
        if p1 == "1":
            lo, hi = self.radio.level_range
            return Result([f"ML1{scale(v, 255, lo, hi):03d}{TERM}"], note=f"监听电平 255→{hi}")
        return Result([f"ML{p1}{v:03d}{TERM}"])

    def _pc_up(self, frame: str) -> Result:
        if self.is_bare(frame):
            return Result([frame])
        body = frame[:-1]
        if len(body) != 5:
            return Result(drop=True, note=f"PC 帧长异常 {len(body)}")
        v = _num(body[2:5])
        if v is None:
            return Result(drop=True, note="PC 数值非法")
        lo, hi = self.radio.pc_range
        val = f"{scale(v, 255, lo, hi):03d}"
        if self.radio.pc_has_p1:      # FTX-1 要带表头选择位，取 1 = 主机
            return Result([f"PC1{val}{TERM}"], note=f"功率 255→{lo}-{hi}（补 P1=1）")
        return Result([f"PC{val}{TERM}"], note=f"功率 255→{lo}-{hi}")

    # ============================================================ 电台 -> 功放
    def to_amp(self, frame: str) -> Result:
        """把电台回来的应答，转换成功放能懂的 FTDX9000 方言。"""
        op = self.opcode(frame)
        try:
            if op in ("FA", "FB"):
                return self._freq_down(frame, op)
            if op in STATE_OPS:
                return self._state_down(frame, op)
            if op == "MD":
                return self._mode_down(frame)
            if op == "RM":
                return self._rm_down(frame)
            if op == "FR":
                return self._fr_down(frame)
            if op == "SH":
                return self._sh_down(frame)
            if op == "IS":
                return self._is_down(frame)
            if op in ("SQ", "MG"):
                return self._level_down(frame, op)
            if op == "ML":
                return self._ml_down(frame)
            if op == "PC":
                return self._pc_down(frame)
            if op == "ID":
                return Result([f"ID{self.id_reply}{TERM}"], note="ID 已映射为 9000 机型码")
            if op in ONLY_9000:
                return Result(drop=True, note=f"{op} 电台不会发出")
            if op in PASSTHROUGH:
                return Result([frame])
            self._warn(f"未知命令 {op} 已原样直通（{self.radio.key}→9000）")
            return Result([frame], note=f"{op} 未知，直通")
        except Exception as e:
            self._warn(f"{frame!r} 转换失败：{e}")
            return Result(drop=True, note=f"{op} 转换异常：{e}")

    def _freq_down(self, frame: str, op: str) -> Result:
        if self.is_bare(frame):
            return Result([frame])
        digits = frame[2:-1]
        hz = _num(digits)
        if hz is None or len(digits) != self.radio.freq_digits:
            return Result(drop=True,
                          note=f"{op} 频率位宽应为 {self.radio.freq_digits}，收到 {len(digits)}")
        if hz > 99_999_999:
            return Result(drop=True, note="频率超出 FTDX9000 的 8 位可表达范围")
        field = check_freq(hz, f"{hz:0{self.amp.freq_digits}d}")
        return Result([f"{op}{field}{TERM}"],
                      note=f"频率 {self.radio.freq_digits}→{self.amp.freq_digits} 位")

    def _state_down(self, frame: str, op: str) -> Result:
        if self.is_bare(frame):
            return Result([frame])
        body = frame[:-1]
        if op == "MR" and len(frame) == 2 + self.radio.mem_len + 1:
            ch = body[2:2 + self.radio.mem_len]
            ch_amp = mem_to(ch, self.radio, self.amp)
            return Result([f"MR{ch_amp}{TERM}"], note=f"MR 信道 {ch}→{ch_amp}")

        st = self._parse_state(frame, self.radio)
        if st is None:
            return Result(drop=True,
                          note=f"{op} 应为 {self.radio.if_len} 字节，实收 {len(frame)}")

        st["mem"] = mem_to(st["mem"], self.radio, self.amp)
        name = mode_to_name(self.radio, st["mode"])
        code = mode_to_code(self.amp, name) if name else None
        if code is None:
            return Result(drop=True, note=f"{op} 模式码 {st['mode']} 无法映射")
        if code != st["mode"]:
            self._warn(f"模式 {st['mode']}({name}) → {code}（FTDX9000 无同名模式，近似映射）")
        st["mode"] = code
        st["p9"] = "00"                       # 9000 的 tone 号无法得知，置 00

        out = self._build_state(st, self.amp, op)
        if len(out) != self.amp.if_len:
            return Result(drop=True, note=f"{op} 生成帧长度异常 {len(out)}")
        return Result([out], note=f"状态帧 {self.radio.if_len}→{self.amp.if_len} 字节")

    def _mode_down(self, frame: str) -> Result:
        if self.is_bare(frame):
            return Result([frame])
        body = frame[:-1]
        if len(body) != 4:
            return Result(drop=True, note=f"MD 帧长异常 {len(body)}")
        p1, name = body[2], mode_to_name(self.radio, body[3])
        if name is None:
            return Result(drop=True, note=f"MD 模式码 {body[3]} 未知")
        code = mode_to_code(self.amp, name)
        if code is None:
            return Result(drop=True, note=f"FTDX9000 无 {name} 类模式")
        return Result([f"MD{p1}{code}{TERM}"], note=f"模式 {name} {body[3]}→{code}")

    def _rm_down(self, frame: str) -> Result:
        body = frame[:-1]
        if len(body) == 3:
            return Result([frame])
        if len(body) != 9:                     # RM + idx(1) + 3 + 3
            return Result(drop=True, note=f"RM 应答长度异常 {len(body)}(应 9)")
        if self.radio.rm_index_digits == self.amp.rm_index_digits:
            return Result([frame])
        idx = body[2]
        v = _num(idx)
        if v is None or v not in RM_101_TO_9000:
            self._warn(f"表头 {idx} 无 9000 对应")
            return Result(local=f"RM04000{TERM}", note=f"表头 {idx} 无对应，回 000")
        p2 = body[3:6]
        return Result([f"RM{RM_101_TO_9000[v]}{p2}{TERM}"],
                      note=f"表头 {idx}→{RM_101_TO_9000[v]}（取左表值）")

    def _fr_down(self, frame: str) -> Result:
        if self.is_bare(frame):
            return Result([frame])
        body = frame[:-1]
        if len(body) != 4:
            return Result(drop=True, note=f"FR 应答长度异常 {len(body)}")
        key = body[2:4]
        if self.radio.fr_style == "dual":
            table = {"00": "0", "01": "1"}
        else:
            table = {"01": "0", "11": "1", "00": "2", "10": "3"}
        if key not in table:
            return Result(drop=True, note=f"FR 取值 {key} 非法")
        return Result([f"FR{table[key]}{TERM}"], note="FR 2 参→1 参")

    def _sh_down(self, frame: str) -> Result:
        if self.is_bare(frame):
            return Result([frame])
        body = frame[:-1]
        if len(body) != 6:
            return Result(drop=True, note=f"SH 帧长异常 {len(body)}")
        p1, v = body[2], _num(body[4:6])
        if v is None:
            return Result(drop=True, note="SH 数值非法")
        v2 = self.amp.sh_center if v == self.radio.sh_center else clamp(
            int(round((v - self.radio.sh_center) * self.amp.sh_max / self.radio.sh_max))
            + self.amp.sh_center, 0, self.amp.sh_max)
        return Result([f"SH{p1}{v2:02d}{TERM}"], note=f"带宽位置 {v:02d}→{v2:02d}")

    def _is_down(self, frame: str) -> Result:
        if self.is_bare(frame):
            return Result([frame])
        body = frame[:-1]
        want = 2 + 1 + (1 if self.radio.is_fixed_slot else 0) + 1 + 4
        if len(body) != want:
            return Result(drop=True, note=f"IS 帧长异常 {len(body)}")
        p1 = body[2]
        off = 3 + (1 if self.radio.is_fixed_slot else 0)
        sign, mag = body[off], _num(body[off + 1:off + 5])
        if mag is None or sign not in "+-":
            return Result(drop=True, note="IS 参数非法")
        mag = clamp(mag, 0, self.amp.is_max)
        return Result([f"IS{p1}{sign}{mag:04d}{TERM}"], note="IS 去掉固定位")

    def _level_down(self, frame: str, op: str) -> Result:
        if self.is_bare(frame):
            return Result([frame])
        body = frame[:-1]
        # FTX-1 的 MG 应答少一个 P1 位（"M G P1 P1 P1 ;" 6 字符）
        if op == "MG" and not self.radio.mg_has_p1 and len(body) == 5:
            v = _num(body[2:5])
            if v is None:
                return Result(drop=True, note="MG 数值非法")
            lo, hi = self.radio.mg_range
            return Result([f"MG0{unscale(v, 255, lo, hi):03d}{TERM}"],
                          note=f"话筒增益 {hi}→255（补 P1=0）")
        if len(body) != 6:
            return Result(drop=True, note=f"{op} 帧长异常 {len(body)}")
        p1, v = body[2], _num(body[3:6])
        if v is None:
            return Result(drop=True, note=f"{op} 数值非法")
        lo, hi = self.radio.mg_range if op == "MG" else self.radio.level_range
        val = f"{unscale(v, 255, lo, hi):03d}"
        if op == "MG" and not self.radio.mg_has_p1:
            return Result([f"{op}0{val}{TERM}"], note=f"刻度 {hi}→255（补 P1=0）")
        return Result([f"{op}{p1}{val}{TERM}"], note=f"刻度 {hi}→255")

    def _ml_down(self, frame: str) -> Result:
        if self.is_bare(frame):
            return Result([frame])
        body = frame[:-1]
        if len(body) != 6:
            return Result(drop=True, note=f"ML 帧长异常 {len(body)}")
        p1, v = body[2], _num(body[3:6])
        if v is None:
            return Result(drop=True, note="ML 数值非法")
        if p1 == "1":
            lo, hi = self.radio.level_range
            return Result([f"ML1{unscale(v, 255, lo, hi):03d}{TERM}"], note=f"监听电平 {hi}→255")
        return Result([f"ML{p1}{v:03d}{TERM}"])

    def _pc_down(self, frame: str) -> Result:
        if self.is_bare(frame):
            return Result([frame])
        body = frame[:-1]
        if len(body) == 6 and self.radio.pc_has_p1:   # FTX-1：PC + 表头 + 3 位
            body = body[:2] + body[3:]
        if len(body) != 5:
            return Result(drop=True, note=f"PC 帧长异常 {len(body)}")
        v = _num(body[2:5])
        if v is None:
            return Result(drop=True, note="PC 数值非法")
        lo, hi = self.radio.pc_range
        return Result([f"PC{unscale(v, 255, lo, hi):03d}{TERM}"], note=f"功率 {lo}-{hi}→255")


# ---------------------------------------------------------------- 自检
def _selftest():
    """逐机型自检：频率双向、状态帧往返、模式映射、ID 应答。"""
    ok = True
    seen = set()
    models = []
    for name, dlg in RADIOS.items():
        if dlg.name in seen:
            continue
        seen.add(dlg.name)
        models.append(dlg.name)

    IF_9000 = "IF" + "001" + "14250000" + "+0000" + "0" + "0" + "2" + "0" + "0" + "00" + "0" + ";"
    assert len(IF_9000) == 27

    print(f"{'机型':<10}{'FA 8→9':<14}{'FA 9→8 还原':<14}{'IF 往返':<10}{'ID':<10}结果")
    for model in models:
        c = Converter(model, "0101")
        d = c.radio

        up = c.to_radio("FA14250000;")
        f9 = up.frames[0] if up.frames else ""
        want9 = f"FA014250000;"
        up_ok = f9 == want9

        back = c.to_amp(f9) if f9 else Result()
        f8 = back.frames[0] if back.frames else ""
        back_ok = f8 == "FA14250000;"

        # 状态帧往返（9000 27 字节 -> 本机型 -> 9000）
        s_up = c.to_radio(IF_9000)
        mid = s_up.frames[0] if s_up.frames else ""
        s_dn = c.to_amp(mid) if mid else Result()
        end = s_dn.frames[0] if s_dn.frames else ""
        if_ok = (len(mid) == d.if_len) and (end == IF_9000)

        idr = c.to_radio("ID;")
        id_ok = idr.local == f"ID0101;"

        good = up_ok and back_ok and if_ok and id_ok
        ok = ok and good
        print(f"{model:<10}{f9:<14}{f8:<14}"
              f"{f'{len(mid)}B':<10}{idr.local:<10}{'OK' if good else 'BAD'}")
        if not if_ok:
            print(f"    IF 往返失败：mid={mid!r}({len(mid)}) end={end!r}")

    # 9000 侧自洽：它自己的 27 字节帧不能被当成读请求
    c0 = Converter("FTDX101MP")
    res = c0.to_radio(IF_9000)
    if not res.frames or len(res.frames[0]) != 28:
        ok = False
        print("[BAD] 27 字节状态帧被误判为读请求")

    print("\n自检", "全部通过" if ok else "存在失败项")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(_selftest())

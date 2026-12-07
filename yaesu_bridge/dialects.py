# -*- coding: utf-8 -*-
"""
方言表：每台机器的 CAT 协议差异，集中在这里描述。

为什么要有这一层
----------------
FTDX9000 与后续机型（FTDX101MP/D、FTX-1、FTDX10、FT-710）的命令集是**同源**的：
同一条命令、同样的字段顺序、同样的 ';' 结束符。差异集中在少数几个可量化的维度上：

    频率位数     8 位（FTDX9000） vs 9 位（后续全部机型）
    状态帧长度   27 / 28 / 30 字节（FTX-1 的信道字段是 5 字符）
    模式码表     是否区分 CW-U/CW-L；FTX-1 还多出 C4FM（H/I，不是十六进制）
    表头索引     2 位（FTDX9000） vs 1 位（后续全部机型）
    刻度         0-255（FTDX9000） vs 0-100（FTDX101 系）
    读命令形式   带选择符 "SQ0;" vs 裸帧 "SQ;"（少数命令反着来）
    个别帧宽     FTX-1 的 MG 少一个 P1 位

把这些量收进一张表，转换逻辑就只有一份，加机型 = 加一行数据，而不是写一套新代码。
这条原则直接压住了最危险的那类 bug：**同一个转换公式写两遍，改了一处忘了另一处**。

本文件的每一个数值都用 pymupdf 按 PDF 词坐标逐列还原过，不靠 OCR 文本流顺序。

依据文档
--------
FTDX9000 : CAT Operation Reference Book, EH010H121 (c)2008
FTDX101  : CAT Operation Reference Manual, 2308-L (c)2023
FT-710   : CAT Operation Reference Manual, 2212-B
FTDX10   : CAT Operation Reference Manual, 2103-C
FTX-1    : CAT Operation Reference Manual, 2508-C
"""

from dataclasses import dataclass
from typing import Dict, Tuple

# ---------------------------------------------------------------- 规范模式名
# 用"名字"做中间表示，而不是直接码表对码表。
# 码值→名字→码值，中间那层名字让"这台机器没有这个模式"变成一个可显式处理的分支，
# 而不是悄悄映射到一个不相干的码。
FALLBACK = {
    "CW-U": ["CW", "CW-U", "CW-L"],
    "CW-L": ["CW-R", "CW-L", "CW-U"],
    "CW": ["CW-U", "CW"],
    "CW-R": ["CW-L", "CW-R"],
    "AM-N": ["AM"],
    "PSK": ["DATA-L", "DATA-U", "RTTY-L"],
    "DATA-FM-N": ["DATA-FM"],
    "C4FM-DN": ["FM", "DATA-FM"],
    "C4FM-VW": ["FM", "DATA-FM"],
}

# 各机型共有的一套（9000 不区分上下边带，单列）
_MD_COMMON = {
    "1": "LSB", "2": "USB", "3": "CW-U", "4": "FM", "5": "AM",
    "6": "RTTY-L", "7": "CW-L", "8": "DATA-L", "9": "RTTY-U",
    "A": "DATA-FM", "B": "FM-N", "C": "DATA-U", "D": "AM-N",
    "E": "PSK", "F": "DATA-FM-N",
}

# FTDX9000：3=CW（无 U/L 之分），7=CW-R
_MD_9000 = {
    "1": "LSB", "2": "USB", "3": "CW", "4": "FM", "5": "AM",
    "6": "RTTY-L", "7": "CW-R", "8": "DATA-L", "9": "RTTY-U",
    "A": "DATA-FM", "B": "FM-N", "C": "DATA-U",
}

# FTX-1 多出 C4FM（G/J 是保留位，不可用）
_MD_FTX1 = dict(_MD_COMMON, **{"H": "C4FM-DN", "I": "C4FM-VW"})


@dataclass(frozen=True)
class Dialect:
    key: str                    # 内部键："9000" / "101" / "710" / "10" / "ftx1"
    name: str                   # 显示名
    freq_digits: int            # FA/FB 频率字段位数
    mem_len: int                # IF/MR/MW 里信道字段的字符数
    id_codes: Tuple[str, ...]   # ID; 的应答码
    md: Dict[str, str]          # 单字符模式码 -> 规范名
    pms: str                    # 频率记忆扫描信道写法："numeric" / "P" / "P-"
    emg: str                    # 紧急信道写法，""=不支持
    rm_index_digits: int        # RM 表头索引位数
    sh_max: int                 # SH（带宽位置）最大值
    sh_center: int              # SH 的"中心"位置值
    is_max: int                 # IS（中频偏移）最大 Hz
    is_fixed_slot: bool         # IS 帧里是否有一个固定的 "0" 位
    fr_style: str               # FR 参数风格："single" / "double" / "dual" / "none"
    pc_range: Tuple[int, int]   # PC 功率刻度
    level_range: Tuple[int, int]  # SQ/AG 刻度
    ai: bool                    # 串口是否支持 AI
    ps: bool                    # 串口是否支持 PS
    ex: bool                    # 是否有 EX 菜单命令
    bare_reads: Tuple[str, ...] = ()       # 哪些命令的"读"是裸帧（不带选择符）
    mg_has_p1: bool = True                 # MG 帧里是否有 P1 选择符
    mg_range: Tuple[int, int] = (0, 100)   # MG 话筒增益刻度
    pc_has_p1: bool = False                # PC 帧里是否有 P1（表头选择）

    @property
    def if_len(self) -> int:
        """
        状态帧总长（含 ';'）：
            IF(2) + 信道 + 频率 + 符号(1) + 偏移(4) + P4..P8(5) + P9(2) + P10(1) + ';'(1)
        """
        return 2 + self.mem_len + self.freq_digits + 1 + 4 + 5 + 2 + 1 + 1


# 9000：8 位频率、27 字节状态帧、模式码不区分上下边带、刻度 0-255
FTDX9000 = Dialect(
    key="9000", name="FTDX9000",
    freq_digits=8, mem_len=3,
    id_codes=("0101", "0102", "0103"),
    md=_MD_9000,
    pms="numeric", emg="",
    rm_index_digits=2, sh_max=31, sh_center=16, is_max=1000, is_fixed_slot=False,
    fr_style="single",
    pc_range=(0, 255), level_range=(0, 255),
    ai=True, ps=True, ex=True,
    mg_range=(0, 255),
)

# FTDX101MP/D：9 位频率、28 字节状态帧、区分 CW-U/CW-L，有 AM-N/PSK/DATA-FM-N
_FTDX101_BASE = dict(
    key="101", name="FTDX101",
    freq_digits=9, mem_len=3,
    id_codes=("0681", "0682"),
    md=_MD_COMMON,
    pms="P", emg="EMG",
    rm_index_digits=1, sh_max=21, sh_center=0, is_max=1200, is_fixed_slot=True,
    fr_style="double",
    pc_range=(5, 100), level_range=(0, 100),
    ai=False, ps=False, ex=True,
    bare_reads=("MG",),
)
_FTDX101MP = Dialect(**dict(_FTDX101_BASE, name="FTDX101MP", pc_range=(5, 200)))
_FTDX101D = Dialect(**dict(_FTDX101_BASE, name="FTDX101D", pc_range=(5, 100)))

# FT-710：与 FTDX101 同构（9 位频率、28 字节），ID=0800，但 SH 到 23、没有 FR
_FT710 = Dialect(
    key="710", name="FT-710",
    freq_digits=9, mem_len=3,
    id_codes=("0800",),
    md=_MD_COMMON,
    pms="P", emg="EMG",
    rm_index_digits=1, sh_max=23, sh_center=0, is_max=1200, is_fixed_slot=True,
    fr_style="none",          # 手册无 FR（clarifier 用 CF、中继频差用 OS）
    pc_range=(5, 100), level_range=(0, 100),
    ai=True, ps=True, ex=True,
    bare_reads=("MG",),
)

# FTDX10：与 FT-710 几乎相同，ID=0761；AG/SM 是 0-255（不过本表的 level_range）
_FTDX10 = Dialect(
    key="10", name="FTDX10",
    freq_digits=9, mem_len=3,
    id_codes=("0761",),
    md=_MD_COMMON,
    pms="P", emg="EMG",
    rm_index_digits=1, sh_max=23, sh_center=0, is_max=1200, is_fixed_slot=True,
    fr_style="none",          # 手册全文无 FR
    pc_range=(5, 100), level_range=(0, 100),
    ai=False, ps=False, ex=True,
    bare_reads=("MG",),
)

# FTX-1：9 位频率，但**信道字段 5 字符 → 状态帧 30 字节**；模式码多出 C4FM；
#        SQ/AG 是 0-255；MG 帧少一个 P1 位；MG/PC 的读是裸帧
_FTX1 = Dialect(
    key="ftx1", name="FTX-1",
    freq_digits=9, mem_len=5,
    id_codes=("0840",),
    md=_MD_FTX1,
    pms="P-", emg="EMGCH",
    rm_index_digits=1, sh_max=23, sh_center=0, is_max=1200, is_fixed_slot=True,
    fr_style="dual",          # FR P1: 00=Dual / 01=Single
    pc_range=(5, 100), level_range=(0, 255),
    ai=True, ps=True, ex=True,
    bare_reads=("MG", "PC"),  # 手册 Read 行就是 "M G ;" / "P C ;"
    mg_has_p1=False,          # "M G P1 P1 P1 ;" 比 9000 少一位
    mg_range=(0, 100),
    pc_has_p1=True,           # "P C P1 P2 P2 P2 ;" 比 9000 多一位表头
)

AMP = FTDX9000

RADIOS = {
    "FTDX101MP": _FTDX101MP,
    "FTDX101D": _FTDX101D,
    "FTDX101": _FTDX101D,
    "FT-710": _FT710,
    "FT710": _FT710,
    "FTDX10": _FTDX10,
    "FTDX-10": _FTDX10,
    "FTX-1": _FTX1,
    "FTX1": _FTX1,
    "FTX-1F": _FTX1,
    "FTX-1P": _FTX1,
}

ALL = {"9000": FTDX9000, "101": _FTDX101D, "710": _FT710, "10": _FTDX10, "ftx1": _FTX1}


def resolve(name: str) -> Dialect:
    """按机型名取方言；认不出时退回 FTDX101（并让上层记警告）。"""
    return RADIOS.get((name or "").upper().replace("_", "-"), _FTDX101D)


def is_known(name: str) -> bool:
    return (name or "").upper().replace("_", "-") in RADIOS


# ---------------------------------------------------------------- 模式码互转
HEX = "0123456789ABCDEF"


def mode_to_name(dlg: Dialect, ch: str):
    """单字符模式码 -> 规范名；该机型没有此码返回 None。"""
    if not ch:
        return None
    return dlg.md.get(ch.upper())


def mode_to_code(dlg: Dialect, name: str):
    """规范名 -> 该方言的模式码字符；表达不了返回 None。"""
    for cand in [name] + FALLBACK.get(name, []):
        for code, nm in dlg.md.items():
            if nm == cand:
                return code
    return None


def mode_name_of(dlg: Dialect, code: str) -> str:
    return dlg.md.get(code.upper(), f"0x{code}")


# 供界面显示用（旧接口：整数键）
MODE_NAMES_101 = {int(k, 16): v for k, v in _MD_COMMON.items()}


# ---------------------------------------------------------------- 信道字段互转
def _mem_kind(mem: str, dlg: Dialect):
    """
    把信道字段归一成 ('num', n) / ('pms', k, 'L'|'U') / ('emg',) / ('band5',) / ('vfo',)
    """
    if not mem:
        return ("vfo",)
    if mem.isdigit():
        n = int(mem)
        if dlg.pms == "numeric" and 100 <= n <= 117:
            k = (n - 100) // 2 + 1
            return ("pms", k, "L" if n % 2 == 0 else "U")
        if n == 0:
            return ("vfo",)
        if 50000 <= n <= 59999 or (dlg.mem_len == 3 and 500 <= n <= 599):
            return ("band5",)
        return ("num", n)
    if dlg.emg and mem.upper() in (dlg.emg, "EMG", "EMGCH"):
        return ("emg",)
    body = mem.upper().lstrip("P").lstrip("-")
    if len(body) >= 2 and body[-1] in "LU" and body[:-1].isdigit():
        return ("pms", int(body[:-1]), body[-1])
    return ("vfo",)


def mem_to(mem: str, src: Dialect, dst: Dialect) -> str:
    """把信道字段从 src 方言翻译成 dst 方言的写法。"""
    kind = _mem_kind(mem, src)
    if kind[0] == "num":
        n = kind[1]
        return f"{n:0{dst.mem_len}d}" if n < 10 ** dst.mem_len else "0" * dst.mem_len
    if kind[0] == "pms":
        _, k, lr = kind
        if dst.pms == "numeric":
            return f"{100 + 2 * (k - 1) + (0 if lr == 'L' else 1):03d}"
        if dst.pms == "P-":
            return f"P-{k:02d}{lr}" if k <= 50 else "0" * dst.mem_len
        return f"P{k}{lr}" if k <= 9 else "0" * dst.mem_len
    if kind[0] == "emg":
        return dst.emg if dst.emg else "0" * dst.mem_len
    return "0" * dst.mem_len          # vfo / band5：目标侧一律当 VFO

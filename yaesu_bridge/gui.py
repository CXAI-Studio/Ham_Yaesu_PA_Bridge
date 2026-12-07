# -*- coding: utf-8 -*-
"""
图形界面。

界面线程只画界面，串口收发全在工作线程，二者用队列通信：
电台掉线、命令超时都不会让界面卡住。

版面自上而下：页眉（名称 + 运行状态）→ 两侧串口 → 机型/ID/启停 →
两侧状态比对面板 → 报文。比对面板是本程序的"仪表盘"：上行是功放看到的，
下行是电台看到的，频率位数不同但数值必须一致。

关窗口默认不是退出，而是缩进托盘继续接驳；托盘右键可以停/启、换机型、
开关后台常驻与开机自启。
"""

import os
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import APP_NAME, __version__
from . import config
from .bridge import Bridge, LogEvent
from .emulators import AmpEmulator, RadioEmulator
from .protocol import MODE_NAMES_101
from .transport import SerialLink, list_com_ports, make_mock_pair

try:
    from .tray import IS_WIN, TrayIcon
except Exception:                                  # 非 Windows 或 ctypes 异常
    TrayIcon = None
    IS_WIN = False

ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.ico")

MODELS = ["FTDX101MP", "FTDX101D", "FT-710", "FTDX10", "FTX-1"]
CODES = ["0101", "0102", "0103"]
BAUDS = ["4800", "9600", "19200", "38400", "57600", "115200"]
FMTS = ["8N2", "8N1"]

# ---------------------------------------------------------------- 设计令牌
# 灰阶优先：界面在去色后仍要有明确的层次，颜色只承担语义（蓝=动作，琥珀=异常）。
# 深色不是把白反过来：用深灰而非纯黑（避免光晕），用明度而非投影表达层级，
# 并把强调色降饱和（蓝 600 → 蓝 400），否则深底上刺眼。
BG       = "#0f1216"      # 页面底色（最深）
SURFACE  = "#171b21"      # 页眉、输入区（比底色亮一档 = 抬升）
SURFACE2 = "#1f242c"      # 悬停、次级按钮
LINE     = "#2a3039"      # 分区分隔线
TEXT     = "#eef1f5"      # 一级文字（非纯白）
TEXT2    = "#aab3c0"      # 二级文字
MUTED    = "#8b94a3"      # 标签、表头
ACCENT   = "#2563eb"      # 主操作填充（配白字 5.2:1）
ACCENT_FG = "#ffffff"     # 主操作上的字
ACCENT_HI = "#60a5fa"     # 链接/次级动作（深底用 400，7.4:1）
PANEL    = "#1b212b"      # 比对面板：靠明度抬起，不靠投影
PANEL_LN = "#2c3442"      # 面板边框/内部分隔
PFG      = "#f2f5f9"      # 面板一级文字
PDIM     = "#9aa4b4"      # 面板次要文字
OK       = "#34d399"      # 语义色同样降饱和
WARN     = "#fbbf24"
DOT_OFF  = "#4b535f"
LOG_BG   = "#0b0e12"      # 报文区比页面更深一层，像终端
LOG_FG   = "#c3ccd9"

# 字号：8 标签 / 9 正文 / 10 强调 / 11 标题，频率用大号等宽
UI   = ("Microsoft YaHei UI", 9)
UI_S = ("Microsoft YaHei UI", 8)
UI_B = ("Microsoft YaHei UI", 10, "bold")
MONO = ("Consolas", 9)
MONO_S = ("Consolas", 8)
MONO_L = ("Consolas", 17, "bold")

LOG_COLORS = {
    "to_radio": "#60a5fa",
    "to_amp":   "#34d399",
    "local":    "#a78bfa",
    "info":     "#8b94a3",
    "warn":     "#fbbf24",
    "error":    "#f87171",
}

MODE_EXTRA = {"H": "C4FM-DN", "I": "C4FM-VW", "J": "—"}


def _mode_name(code):
    """模式码转显示名；1..C 两代同名，D 以后只在新机型上出现。"""
    if not isinstance(code, str) or not code:
        return ""
    u = code.upper()
    if u in "0123456789ABCDEF":
        return MODE_NAMES_101.get(int(u, 16), u)
    return MODE_EXTRA.get(u, u)


class App(tk.Tk):
    def __init__(self, hidden=False, demo=False, use_tray=True):
        self.cfg = config.load()
        super().__init__()

        self.title(APP_NAME)
        self.configure(bg=BG)
        self.geometry(self.cfg.get("geometry") or "880x600")
        self.minsize(820, 560)
        try:
            self.iconbitmap(ICON)
        except Exception:
            pass

        self.bridge = None
        self._links = []
        self._demo = []
        self._events = queue.Queue()
        self._log_lines = 0
        self._snap = {}
        self._tray = None
        self._tray_ok = False
        self._quitting = False

        self.v_model = tk.StringVar(value=self.cfg.get("model", "FTDX101MP"))
        self.v_code = tk.StringVar(value=self.cfg.get("code", "0101"))
        self.v_id = self.v_code                       # 兼容旧名
        self.v_resident = tk.BooleanVar(value=bool(self.cfg.get("resident", True)))
        self.v_reconnect = tk.BooleanVar(value=bool(self.cfg.get("reconnect", True)))
        self.v_timeout = tk.StringVar(value=str(self.cfg.get("timeout_ms", 400)))
        self.v_ai = tk.StringVar(value=str(self.cfg.get("ai_ms", 300)))

        self._setup_theme()
        self._build()
        self._refresh_ports()
        self.after(60, self._dark_titlebar)

        if use_tray and IS_WIN and TrayIcon is not None:
            self._start_tray()

        self.after(80, self._drain)
        self.after(120, self._poll_tray)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        if demo:
            self.after(120, self._start_demo)
        if hidden:
            self.after(60, self.withdraw)

    # ================================================================ 主题
    def _setup_theme(self):
        """ttk 在 Windows 默认用 vista 主题，几乎不吃颜色；换成 clam 才能染。"""
        self.configure(bg=BG)
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure(
            "TCombobox",
            fieldbackground=SURFACE, background=SURFACE, foreground=TEXT,
            arrowcolor=TEXT2, bordercolor=LINE, lightcolor=SURFACE,
            darkcolor=SURFACE, insertcolor=TEXT, padding=4,
            selectbackground=SURFACE, selectforeground=TEXT)
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", SURFACE), ("disabled", BG)],
            foreground=[("readonly", TEXT), ("disabled", MUTED)],
            background=[("readonly", SURFACE), ("active", SURFACE2)],
            arrowcolor=[("active", TEXT)],
            bordercolor=[("focus", ACCENT_HI)])
        # 下拉的边框容器是 ttk::frame，只认 style；默认浅灰，会漏出一圈亮边
        style.configure("ComboboxPopdownFrame", background=SURFACE,
                        bordercolor=LINE, lightcolor=SURFACE,
                        darkcolor=SURFACE, relief="flat", borderwidth=1)

        style.configure(
            "TCombobox.Listbox",
            background=SURFACE, foreground=TEXT,
            selectBackground=ACCENT, selectForeground=ACCENT_FG,
            borderwidth=0)

        for orient, name in (("Vertical", "Vertical.TScrollbar"),
                             ("Horizontal", "Horizontal.TScrollbar")):
            style.configure(
                name, background=SURFACE2, troughcolor=BG,
                bordercolor=BG, arrowcolor=TEXT2, darkcolor=SURFACE2,
                lightcolor=SURFACE2, relief="flat", width=11, gripcount=0)
            style.map(name, background=[("active", "#2c3442")])

        # 下拉列表是 Tk 内部建的 Listbox，只能走 option 数据库
        for pat, val in (
            ("*TCombobox*Listbox.background", SURFACE),
            ("*TCombobox*Listbox.foreground", TEXT),
            ("*TCombobox*Listbox.selectBackground", ACCENT),
            ("*TCombobox*Listbox.selectForeground", ACCENT_FG),
            ("*TCombobox*Listbox.borderWidth", "0"),
        ):
            try:
                self.option_add(pat, val)
            except Exception:
                pass

    def _tint_popdown(self, cb):
        """下拉容器由 ttk 内部创建，默认底色是 SystemButtonFace（浅灰）。

        Listbox 自己已经是深色，但那圈容器底会漏出来一圈亮边，所以弹出瞬间补染。
        """
        try:
            pop = str(self.tk.call("ttk::combobox::PopdownWindow", str(cb)))
            self.tk.call(pop, "configure", "-background", SURFACE)
        except Exception:
            pass

    def _dark_titlebar(self):
        """让标题栏也跟着变深；失败就算了，不影响功能。

        GetParent(winfo_id()) 拿到的是内层包装窗口，深色对它无效，
        必须用 GetAncestor(GA_ROOT=2) 才是真正带标题栏的顶层窗口。
        """
        try:
            import ctypes
            u32 = ctypes.windll.user32
            hwnd = u32.GetAncestor(self.winfo_id(), 2)
            if not hwnd:
                return
            val = ctypes.c_int(1)
            for attr in (20, 19):          # 20 = 新构建，19 = 旧版
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                        ctypes.c_void_p(hwnd), ctypes.c_int(attr),
                        ctypes.byref(val), ctypes.sizeof(val)) == 0:
                    break
            # 改了属性要让窗口重绘一次，否则要等拖动才生效
            for flag in (0x0001, 0x0002, 0x0004, 0x0020):   # 非客户区重算
                u32.RedrawWindow(ctypes.c_void_p(hwnd), None, None, flag)
        except Exception:
            pass

    # ================================================================ 界面
    def _build(self):
        # ---- 页眉：名称 + 版本 + 运行状态 ----
        head = tk.Frame(self, bg=SURFACE, height=54)
        head.pack(fill="x")
        head.pack_propagate(False)

        tk.Label(head, text=APP_NAME, bg=SURFACE, fg=TEXT,
                 font=("Microsoft YaHei UI", 11, "bold")).pack(side="left", padx=(20, 8))
        tk.Label(head, text=f"v{__version__}", bg=SURFACE, fg=MUTED,
                 font=UI_S).pack(side="left")

        self.status = tk.StringVar(value="已停止")
        tk.Label(head, textvariable=self.status, bg=SURFACE, fg=TEXT2,
                 font=UI_S).pack(side="right", padx=(0, 20))
        self.dot = tk.Canvas(head, width=8, height=8, bg=SURFACE,
                             highlightthickness=0, bd=0)
        self.dot.pack(side="right", padx=(0, 6))
        self._dot = self.dot.create_oval(1, 1, 7, 7, fill=DOT_OFF, outline="")

        tk.Frame(self, bg=LINE, height=1).pack(fill="x")

        # ---- 主体 ----
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=20, pady=(16, 16))
        body.columnconfigure(0, weight=1)
        body.rowconfigure(4, weight=1)

        # ---- 两侧串口 ----
        conn = tk.Frame(body, bg=BG)
        conn.grid(row=0, column=0, sticky="ew")
        conn.columnconfigure(1, weight=1, minsize=240)

        for col, txt, pad in ((1, "串口", (0, 0)), (2, "波特率", (10, 0)),
                              (3, "格式", (8, 0))):
            tk.Label(conn, text=txt, bg=BG, fg=MUTED, font=UI_S).grid(
                row=0, column=col, sticky="w", padx=pad, pady=(0, 6))

        self.cb_port_a, self.cb_baud_a, self.cb_fmt_a = self._port_row(
            conn, 1, "A", "功放",
            self.cfg.get("baud_a", "4800"), self.cfg.get("fmt_a", "8N2"))
        self.cb_port_b, self.cb_baud_b, self.cb_fmt_b = self._port_row(
            conn, 2, "B", "电台",
            self.cfg.get("baud_b", "38400"), self.cfg.get("fmt_b", "8N1"))

        tk.Button(conn, text="刷新", command=self._refresh_ports,
                  bg=BG, fg=ACCENT_HI, activebackground=SURFACE2,
                  activeforeground="#93c5fd", relief="flat", bd=0,
                  highlightthickness=0, font=UI, cursor="hand2",
                  padx=10).grid(row=1, column=4, rowspan=2, padx=(12, 0))

        # ---- 机型 / ID / 启停 ----
        opts = tk.Frame(body, bg=BG)
        opts.grid(row=1, column=0, sticky="ew", pady=(16, 0))
        opts.columnconfigure(5, weight=1)

        tk.Label(opts, text="电台机型", bg=BG, fg=TEXT2,
                 font=UI_S).grid(row=0, column=0, padx=(0, 8))
        self.cb_model = ttk.Combobox(opts, textvariable=self.v_model, width=11,
                                     state="readonly", values=MODELS, font=UI)
        self.cb_model.grid(row=0, column=1)
        self.cb_model.bind("<<ComboboxSelected>>", lambda _e: self._on_model())
        self.cb_model.bind("<<ComboboxDropdown>>",
                           lambda e: self._tint_popdown(e.widget))

        tk.Label(opts, text="ID", bg=BG, fg=TEXT2,
                 font=UI_S).grid(row=0, column=2, padx=(20, 8))
        self.cb_code = ttk.Combobox(opts, textvariable=self.v_code, width=5,
                                    state="readonly", values=CODES, font=UI)
        self.cb_code.grid(row=0, column=3)
        self.cb_code.bind("<<ComboboxSelected>>", lambda _e: self._snapshot())
        self.cb_code.bind("<<ComboboxDropdown>>",
                          lambda e: self._tint_popdown(e.widget))

        self.btn_run = tk.Button(opts, text="启动", width=6, command=self._toggle,
                                 relief="flat", bd=0, highlightthickness=1,
                                 font=UI_B, cursor="hand2", padx=16, pady=6)
        self.btn_run.grid(row=0, column=6, sticky="e")
        self._paint_btn(False)

        # ---- 比对面板 ----
        sec = tk.Frame(body, bg=BG)
        sec.grid(row=2, column=0, sticky="ew", pady=(24, 0))
        sec.columnconfigure(0, weight=1)

        tk.Label(sec, text="两侧状态", bg=BG, fg=MUTED,
                 font=UI_S).grid(row=0, column=0, sticky="w", pady=(0, 8))
        self.lb_sync = tk.Label(sec, text="", bg=BG, fg=MUTED, font=UI_S,
                                anchor="e")
        self.lb_sync.grid(row=0, column=1, sticky="e", pady=(0, 8))

        panel = tk.Frame(sec, bg=PANEL, highlightthickness=1,
                         highlightbackground=PANEL_LN, bd=0)
        panel.grid(row=1, column=0, columnspan=2, sticky="ew")
        panel.columnconfigure(5, weight=1)

        self.row_a = self._panel_row(panel, 0, "A", "功放")
        tk.Frame(panel, bg=PANEL_LN, height=1).grid(
            row=1, column=0, columnspan=6, sticky="ew", padx=18)
        self.row_b = self._panel_row(panel, 2, "B", "电台")

        # ---- 报文 ----
        lh = tk.Frame(body, bg=BG)
        lh.grid(row=3, column=0, sticky="ew", pady=(24, 8))
        lh.columnconfigure(0, weight=1)

        tk.Label(lh, text="报文", bg=BG, fg=MUTED,
                 font=UI_S).grid(row=0, column=0, sticky="w")
        self.lb_stats = tk.Label(lh, text="", bg=BG, fg=MUTED,
                                 font=MONO_S, anchor="e")
        self.lb_stats.grid(row=0, column=1, sticky="e")

        box = tk.Frame(body, bg=LINE)
        box.grid(row=4, column=0, sticky="nsew")
        box.rowconfigure(0, weight=1)
        box.columnconfigure(0, weight=1)

        self.log = tk.Text(box, height=6, wrap="none", font=MONO,
                           bg=LOG_BG, fg=LOG_FG, relief="flat", bd=0,
                           highlightthickness=0, padx=10, pady=8,
                           insertbackground=TEXT, selectbackground="#1d4ed8",
                           selectforeground="#ffffff")
        ysb = ttk.Scrollbar(box, orient="vertical", command=self.log.yview)
        xsb = ttk.Scrollbar(box, orient="horizontal", command=self.log.xview)
        self.log.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)
        self.log.grid(row=0, column=0, sticky="nsew", padx=1, pady=1)
        ysb.grid(row=0, column=1, sticky="ns")
        xsb.grid(row=1, column=0, sticky="ew")

        for k, c in LOG_COLORS.items():
            self.log.tag_configure(k, foreground=c)
        self._log_menu()

    def _port_row(self, parent, row, tag, role, baud, fmt):
        """一行设备：A/B 角色 + 串口 + 波特率 + 帧格式。"""
        who = tk.Frame(parent, bg=BG)
        who.grid(row=row, column=0, sticky="w", pady=3)
        tk.Label(who, text=tag, bg=BG, fg=TEXT,
                 font=("Microsoft YaHei UI", 10, "bold")).pack(side="left")
        tk.Label(who, text=role, bg=BG, fg=MUTED, font=UI_S).pack(
            side="left", padx=(6, 0))

        cb = ttk.Combobox(parent, state="readonly", width=30, font=UI)
        cb.grid(row=row, column=1, sticky="ew", pady=3)

        b = ttk.Combobox(parent, state="readonly", width=7, values=BAUDS, font=UI)
        b.set(baud)
        b.grid(row=row, column=2, padx=(10, 0), pady=3)

        f = ttk.Combobox(parent, state="readonly", width=5, values=FMTS, font=UI)
        f.set(fmt)
        f.grid(row=row, column=3, padx=(8, 0), pady=3)

        for w in (cb, b, f):
            w.bind("<<ComboboxDropdown>>",
                   lambda e: self._tint_popdown(e.widget))

        return cb, b, f

    def _panel_row(self, parent, row, tag, role):
        """比对面板的一行：角色 / 频率 / 模式 / 收发 / 原始帧。"""
        pad = dict(pady=11)
        tk.Label(parent, text=tag, bg=PANEL, fg=PFG,
                 font=("Microsoft YaHei UI", 10, "bold")).grid(
            row=row, column=0, padx=(18, 6), sticky="w", **pad)
        tk.Label(parent, text=role, bg=PANEL, fg=PDIM, font=UI_S,
                 width=4, anchor="w").grid(
            row=row, column=1, padx=(0, 12), sticky="w", **pad)

        freq = tk.Label(parent, text="—", bg=PANEL, fg=PFG, font=MONO_L,
                        width=13, anchor="w")
        freq.grid(row=row, column=2, sticky="w", **pad)

        mode = tk.Label(parent, text="", bg=PANEL, fg=PDIM, font=MONO,
                        width=7, anchor="w")
        mode.grid(row=row, column=3, padx=(0, 16), sticky="w", **pad)

        chip = tk.Label(parent, text="", bg=PANEL, fg=PDIM,
                        font=("Microsoft YaHei UI", 8, "bold"), width=4)
        chip.grid(row=row, column=4, sticky="w", **pad)

        raw = tk.Label(parent, text="", bg=PANEL, fg=PDIM, font=MONO_S,
                       anchor="e")
        raw.grid(row=row, column=5, sticky="e", padx=(12, 18), **pad)
        return {"freq": freq, "mode": mode, "chip": chip, "raw": raw}

    def _paint_btn(self, running):
        """主按钮：未运行时实心（主操作），运行时描边（次要操作）。"""
        if running:
            self.btn_run.configure(text="停止", bg=SURFACE2, fg=TEXT2,
                                   activebackground="#2b323c",
                                   activeforeground=TEXT,
                                   highlightbackground=SURFACE2,
                                   highlightcolor=SURFACE2)
        else:
            self.btn_run.configure(text="启动", bg=ACCENT, fg=ACCENT_FG,
                                   activebackground="#2563eb",
                                   activeforeground=ACCENT_FG,
                                   highlightbackground=ACCENT,
                                   highlightcolor=ACCENT_HI)

    def _paint_status(self, running):
        self.dot.itemconfigure(self._dot, fill=OK if running else DOT_OFF)
        self.status.set("运行中" if running else "已停止")

    def _log_menu(self):
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="清空", command=self._clear_log)
        m.add_command(label="保存", command=self._save_log)
        m.add_command(label="复制全部", command=self._copy_log)

        def popup(ev):
            try:
                m.tk_popup(ev.x_root, ev.y_root)
            finally:
                m.grab_release()
        self.log.bind("<Button-3>", popup)

    # ================================================================ 端口
    def _refresh_ports(self):
        ports = list_com_ports()
        vals = [f"{d}  —  {desc}" for d, desc in ports] or ["—"]
        for cb, cfg_key in ((self.cb_port_a, "port_a"), (self.cb_port_b, "port_b")):
            want = self.cfg.get(cfg_key) or ""
            cur = cb.get()
            cb["values"] = vals
            pick = ""
            for v in vals:
                if want and v.startswith(want):
                    pick = v
                    break
            if not pick:
                pick = cur if cur in vals else vals[0]
            cb.set(pick)

    @staticmethod
    def _port_of(cb):
        t = (cb.get() or "").strip()
        dev = t.split()[0] if t else ""
        return dev if dev.startswith("COM") or dev.startswith("/") else ""

    # ================================================================ 启停
    def _toggle(self):
        if self.bridge and self.bridge.running:
            self._stop()
        else:
            self._start()

    def _make_links(self):
        pa, pb = self._port_of(self.cb_port_a), self._port_of(self.cb_port_b)
        if not pa or not pb:
            raise ValueError("未选择串口")
        if pa == pb:
            raise ValueError("两侧不能使用同一个串口")
        rts = bool(self.cfg.get("rts", False))
        a = SerialLink(pa, int(self.cb_baud_a.get()),
                       int(self.cb_fmt_a.get()[2]), rts, name=f"A:{pa}")
        b = SerialLink(pb, int(self.cb_baud_b.get()),
                       int(self.cb_fmt_b.get()[2]), rts, name=f"B:{pb}")
        a.open()
        b.open()
        return a, b

    def _start(self):
        if self.bridge and self.bridge.running:
            return
        try:
            a, b = self._make_links()
        except Exception as e:
            self._show()
            messagebox.showerror("无法启动", str(e), parent=self)
            return
        self.cfg["port_a"] = self._port_of(self.cb_port_a)
        self.cfg["port_b"] = self._port_of(self.cb_port_b)
        self.cfg["baud_a"] = self.cb_baud_a.get()
        self.cfg["baud_b"] = self.cb_baud_b.get()
        self.cfg["fmt_a"] = self.cb_fmt_a.get()
        self.cfg["fmt_b"] = self.cb_fmt_b.get()
        config.save(self.cfg)

        self._links = [a, b]
        self._run_bridge(a, b)

    def _start_demo(self):
        """无硬件自检入口（界面不暴露，仅供测试与本机验证）。"""
        if self.bridge and self.bridge.running:
            return
        amp_bridge, amp_dev = make_mock_pair("A-BRIDGE", "A-AMP")
        rad_bridge, rad_dev = make_mock_pair("B-BRIDGE", "B-RADIO")
        self._demo = [AmpEmulator(amp_dev, interval=0.4).start(),
                      RadioEmulator(rad_dev, self.v_model.get()).start()]
        self._links = [amp_bridge, rad_bridge]
        self._run_bridge(amp_bridge, rad_bridge)

    def _run_bridge(self, a, b):
        self.bridge = Bridge(
            amp_link=a, radio_link=b,
            model=self.v_model.get(),
            id_reply=self.v_code.get(),
            radio_timeout_ms=int(self.v_timeout.get() or 400),
            ai_period_ms=int(self.v_ai.get() or 300),
            auto_reconnect=self.v_reconnect.get(),
            on_log=lambda ev: self._events.put(("log", ev)),
            on_state=lambda st: self._events.put(("state", st)),
        )
        self.bridge.start()
        self._paint_btn(True)
        self._paint_status(True)
        self._snapshot()

    def _stop(self):
        if self.bridge:
            self.bridge.stop()
            self.bridge = None
        for lk in self._links:
            try:
                lk.close()
            except Exception:
                pass
        self._links = []
        for d in self._demo:
            try:
                d.stop()
            except Exception:
                pass
        self._demo = []
        self._paint_btn(False)
        self._paint_status(False)
        self.lb_stats.configure(text="")
        self.lb_sync.configure(text="", fg=MUTED)
        for row in (self.row_a, self.row_b):
            row["freq"].configure(text="—", fg=PFG)
            row["mode"].configure(text="")
            row["chip"].configure(text="", bg=PANEL)
            row["raw"].configure(text="", fg=PDIM)
        self._snapshot()

    # ================================================================ 日志
    def _append_log(self, kind, text):
        self.log.insert("end", text + "\n", kind)
        self._log_lines += 1
        if self._log_lines > 4000:
            self.log.delete("1.0", "1500.0")
            self._log_lines -= 1500
        self.log.see("end")

    def _clear_log(self):
        self.log.delete("1.0", "end")
        self._log_lines = 0

    def _save_log(self):
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".txt",
                                         filetypes=[("文本", "*.txt")])
        if not p:
            return
        try:
            with open(p, "w", encoding="utf-8") as f:
                f.write(self.log.get("1.0", "end"))
        except Exception as e:
            messagebox.showerror("保存失败", str(e), parent=self)

    def _copy_log(self):
        try:
            self.clipboard_clear()
            self.clipboard_append(self.log.get("1.0", "end").rstrip())
        except Exception:
            pass

    # ================================================================ 事件泵
    def _drain(self):
        if self._quitting:
            return
        try:
            for _ in range(300):
                kind, payload = self._events.get_nowait()
                if kind == "log":
                    self._render_log(payload)
                elif kind == "state":
                    self._render_state(payload)
        except queue.Empty:
            pass
        if not self._quitting:
            try:
                self.after(80, self._drain)
            except Exception:
                pass

    def _render_log(self, ev: LogEvent):
        ts = time.strftime("%H:%M:%S", time.localtime(ev.ts)) + \
             f".{int(ev.ts * 1000) % 1000:03d}"
        if ev.kind == "to_radio":
            text = f"{ts} ▶ {ev.amp:<12}→ {ev.radio:<30}{ev.note}"
        elif ev.kind == "to_amp":
            text = f"{ts} ◀ {ev.radio:<30}→ {ev.amp:<12}{ev.note}"
        elif ev.kind == "local":
            text = f"{ts} · {ev.amp:<12}→ {ev.radio:<30}{ev.note}"
        elif ev.kind == "warn":
            text = f"{ts} ! {ev.note}"
        elif ev.kind == "error":
            text = f"{ts} ✕ {ev.note}"
        else:
            text = f"{ts} · {ev.note}"
        self._append_log(ev.kind if ev.kind in LOG_COLORS else "info", text)

    def _render_state(self, st: dict):
        fa, fb = st.get("amp_freq"), st.get("radio_freq")
        differ = isinstance(fa, int) and isinstance(fb, int) and fa != fb

        for row, side in ((self.row_a, "amp"), (self.row_b, "radio")):
            f = st.get(side + "_freq")
            row["freq"].configure(
                text=f"{f / 1e6:,.6f} MHz" if isinstance(f, int) else "—",
                fg=WARN if differ else PFG)

            name = _mode_name(st.get(side + "_mode"))
            row["mode"].configure(text=name)

            tx = st.get(side + "_tx")
            if tx in ("1", "2"):
                row["chip"].configure(text="TX", bg=WARN, fg="#1a1205")
            elif tx is not None:
                row["chip"].configure(text="RX", bg=PANEL, fg=PDIM)
            else:
                row["chip"].configure(text="", bg=PANEL)

            ts = st.get(side + "_ts")
            row["raw"].configure(
                text=st.get(side + "_raw") or
                     (time.strftime("%H:%M:%S", time.localtime(ts)) if ts else ""),
                fg=PDIM)

        # 两侧数值不一致时，右下角直接给出偏差，省得自己去减
        if differ:
            self.row_b["raw"].configure(text=f"Δ {(fb - fa) / 1e6:+.6f} MHz",
                                        fg=WARN)
            self.lb_sync.configure(text="频率偏差", fg=WARN)
        elif isinstance(fa, int) and isinstance(fb, int):
            self.lb_sync.configure(text="两侧一致", fg=OK)
        else:
            self.lb_sync.configure(text="", fg=MUTED)

        self.lb_stats.configure(
            text=f"转换 {st.get('translated', 0)}   超时 {st.get('timeout', 0)}   "
                 f"错误 {st.get('error', 0)}")

    # ================================================================ 托盘
    def _snapshot(self):
        try:
            self._snap = {
                "running": bool(self.bridge and self.bridge.running),
                "model": self.v_model.get(),
                "models": MODELS,
                "code": self.v_code.get(),
                "codes": CODES,
                "resident": bool(self.v_resident.get()),
                "autostart": config.autostart_enabled(),
                "reconnect": bool(self.v_reconnect.get()),
                "rts": bool(self.cfg.get("rts", False)),
            }
        except Exception:
            pass

    def _start_tray(self):
        try:
            self._tray = TrayIcon(ICON, "Yaesu CAT 接驳器")
            self._snapshot()
            self._tray_ok = self._tray.start(lambda: self._snap)
        except Exception:
            self._tray = None
            self._tray_ok = False

    def _poll_tray(self):
        if self._quitting:
            return
        if self._tray is not None:
            try:
                while True:
                    self._do_tray(self._tray.commands.get_nowait())
            except queue.Empty:
                pass
        if not self._quitting:
            try:
                self.after(120, self._poll_tray)
            except Exception:
                pass

    def _do_tray(self, cmd):
        if cmd == "show":
            self._show()
        elif cmd == "start":
            self._show()
            self._start()
        elif cmd == "stop":
            self._stop()
        elif cmd == "quit":
            self._quit()
        elif cmd.startswith("model:"):
            self.v_model.set(cmd.split(":", 1)[1])
            self._on_model()
        elif cmd.startswith("code:"):
            self.v_code.set(cmd.split(":", 1)[1])
            self.cfg["code"] = self.v_code.get()
            config.save(self.cfg)
            self._snapshot()
        elif cmd.startswith("resident:"):
            self.v_resident.set(cmd.endswith("1"))
            self.cfg["resident"] = self.v_resident.get()
            config.save(self.cfg)
            self._snapshot()
        elif cmd.startswith("reconnect:"):
            self.v_reconnect.set(cmd.endswith("1"))
            self.cfg["reconnect"] = self.v_reconnect.get()
            config.save(self.cfg)
            self._snapshot()
        elif cmd.startswith("rts:"):
            self.cfg["rts"] = cmd.endswith("1")
            config.save(self.cfg)
            self._snapshot()
        elif cmd.startswith("autostart:"):
            config.set_autostart(cmd.endswith("1"))
            self._snapshot()

    def _on_model(self):
        if self.bridge and self.bridge.running:
            self._stop()
            self.bridge = None
            self._start()
        self.cfg["model"] = self.v_model.get()
        config.save(self.cfg)
        self._snapshot()

    def _show(self):
        try:
            self.deiconify()
            self.lift()
            self.focus_force()
        except Exception:
            pass

    # ================================================================ 关闭
    def _on_close(self):
        if self.v_resident.get() and self._tray_ok:
            self.withdraw()
            return
        self._quit()

    def _quit(self):
        if self._quitting:
            return
        self._quitting = True
        try:
            self.cfg["geometry"] = self.geometry()
            self.cfg["model"] = self.v_model.get()
            self.cfg["code"] = self.v_code.get()
            self.cfg["resident"] = self.v_resident.get()
            self.cfg["reconnect"] = self.v_reconnect.get()
            config.save(self.cfg)
        except Exception:
            pass
        self._stop()
        if self._tray is not None:
            try:
                self._tray.stop()
            except Exception:
                pass
            self._tray = None
        self.destroy()

    def destroy(self):
        self._quitting = True
        if self._tray is not None:
            try:
                self._tray.stop()
            except Exception:
                pass
            self._tray = None
        super().destroy()


def main(hidden=False, demo=False):
    app = App(hidden=hidden, demo=demo)
    app.mainloop()

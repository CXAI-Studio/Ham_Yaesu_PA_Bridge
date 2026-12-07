# -*- coding: utf-8 -*-
"""
Windows 托盘图标：纯 ctypes 调 Shell_NotifyIcon，不依赖 pystray。

为什么不用 pystray：`AAAA/` 是"最小运行环境"，用户拷走就能跑。
多一个第三方包，就多一次装不上的机会。这里只用 Python 自带的 ctypes。

线程模型
--------
Win32 的窗口消息循环必须跑在**创建窗口的那个线程**里，所以托盘独占一个后台线程：
    托盘线程：RegisterClass -> CreateWindow -> Shell_NotifyIcon -> GetMessage 循环
    主线程（Tk）：只做两件事——写一份状态快照、读一个命令队列
两边靠 queue + 一个 dict 快照通信，互不直接调用对方，避免跨线程操作 Tk。

命令一律用字符串标识（"show" / "start" / "model:FTX-1" ...），
主线程负责解释，托盘线程完全不关心它们是什么意思。
"""

import ctypes
import queue
import threading

IS_WIN = __import__("sys").platform == "win32"

if IS_WIN:
    import ctypes.wintypes as wt

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)

    WM_APP = 0x8000
    WM_TRAY = WM_APP + 1
    WM_CLOSE = 0x0010
    WM_DESTROY = 0x0002
    WM_NULL = 0x0000
    WM_LBUTTONUP = 0x0202
    WM_LBUTTONDBLCLK = 0x0203
    WM_RBUTTONUP = 0x0205

    NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
    NIF_MESSAGE, NIF_ICON, NIF_TIP = 0x01, 0x02, 0x04

    IMAGE_ICON = 1
    LR_LOADFROMFILE = 0x0010
    LR_DEFAULTSIZE = 0x0040

    MF_STRING = 0x0000
    MF_POPUP = 0x0010
    MF_SEPARATOR = 0x0800
    MF_CHECKED = 0x0008
    MF_GRAYED = 0x0001
    TPM_RIGHTBUTTON = 0x0002
    TPM_RETURNCMD = 0x0100
    TPM_NONOTIFY = 0x0080

    WS_EX_TOOLWINDOW = 0x00000080
    SM_CXSMICON = 49

    WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT,
                                 wt.WPARAM, wt.LPARAM)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [("style", wt.UINT),
                    ("lpfnWndProc", WNDPROC),
                    ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wt.HINSTANCE),
                    ("hIcon", wt.HANDLE),
                    ("hCursor", wt.HANDLE),
                    ("hbrBackground", wt.HANDLE),
                    ("lpszMenuName", wt.LPCWSTR),
                    ("lpszClassName", wt.LPCWSTR)]

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD),
                    ("Data3", wt.WORD), ("Data4", ctypes.c_ubyte * 8)]

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [("cbSize", wt.DWORD),
                    ("hWnd", wt.HWND),
                    ("uID", wt.UINT),
                    ("uFlags", wt.UINT),
                    ("uCallbackMessage", wt.UINT),
                    ("hIcon", wt.HANDLE),
                    ("szTip", wt.WCHAR * 128),
                    ("dwState", wt.DWORD),
                    ("dwStateMask", wt.DWORD),
                    ("szInfo", wt.WCHAR * 256),
                    ("uVersion", wt.UINT),
                    ("szInfoTitle", wt.WCHAR * 64),
                    ("dwInfoFlags", wt.DWORD),
                    ("guidItem", GUID),
                    ("hBalloonIcon", wt.HANDLE)]

    # 64 位下必须逐条声明签名，否则句柄被当成 int 截断（OverflowError）
    user32.CreateWindowExW.argtypes = [
        wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wt.HWND, wt.HANDLE, wt.HINSTANCE, ctypes.c_void_p]
    user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    user32.DefWindowProcW.restype = ctypes.c_ssize_t
    user32.RegisterClassW.argtypes = [ctypes.c_void_p]
    user32.DestroyWindow.argtypes = [wt.HWND]
    user32.DestroyIcon.argtypes = [wt.HANDLE]
    user32.GetMessageW.argtypes = [ctypes.c_void_p, wt.HWND, wt.UINT, wt.UINT]
    user32.GetMessageW.restype = ctypes.c_int
    user32.TranslateMessage.argtypes = [ctypes.c_void_p]
    user32.DispatchMessageW.argtypes = [ctypes.c_void_p]
    user32.DispatchMessageW.restype = ctypes.c_ssize_t
    user32.PostQuitMessage.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    user32.GetCursorPos.argtypes = [ctypes.c_void_p]
    user32.TrackPopupMenu.argtypes = [wt.HANDLE, wt.UINT, ctypes.c_int, ctypes.c_int,
                                      ctypes.c_int, wt.HWND, ctypes.c_void_p]

    user32.CreatePopupMenu.restype = wt.HANDLE
    user32.AppendMenuW.argtypes = [wt.HANDLE, wt.UINT, ctypes.c_size_t, wt.LPCWSTR]
    user32.TrackPopupMenu.restype = ctypes.c_int
    user32.LoadImageW.restype = wt.HANDLE
    user32.LoadImageW.argtypes = [wt.HINSTANCE, wt.LPCWSTR, wt.UINT,
                                  ctypes.c_int, ctypes.c_int, wt.UINT]
    user32.CreateWindowExW.restype = wt.HWND
    user32.RegisterClassW.restype = wt.ATOM
    user32.DestroyMenu.argtypes = [wt.HANDLE]
    user32.SetForegroundWindow.argtypes = [wt.HWND]
    user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    shell32.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
    kernel32.GetModuleHandleW.restype = wt.HINSTANCE


# ---------------------------------------------------------------- 菜单项 id
ID_SHOW = 1000
ID_START = 1001
ID_STOP = 1002
ID_MODEL = 1100          # + 序号
ID_CODE = 1200           # + 序号
ID_RESIDENT = 1300
ID_AUTOSTART = 1301
ID_RECONNECT = 1302
ID_RTS = 1303
ID_QUIT = 1900


class TrayIcon:
    """
    一个托盘图标 + 右键菜单。

    state_provider() 返回快照 dict：
        {"running":bool, "model":str, "models":[...], "code":str, "codes":[...],
         "resident":bool, "autostart":bool, "reconnect":bool}
    commands 队列里放字符串：show / start / stop / model:XXX / code:XXX /
                              resident:1 / autostart:1 / reconnect:1 / quit
    """

    def __init__(self, icon_path, tooltip="Yaesu CAT"):
        self.icon_path = icon_path
        self.tooltip = tooltip
        self.commands = queue.Queue()
        self.state_provider = lambda: {}

        self._thread = None
        self._hwnd = None
        self._hicon = None
        self._added = False
        self._ready = threading.Event()
        self._stop_req = False
        self._wndproc = None          # 必须持有引用，否则回调被 GC

    # ------------------------------------------------------------ 生命周期
    def start(self, state_provider=None):
        if not IS_WIN:
            return False
        if state_provider:
            self.state_provider = state_provider
        self._thread = threading.Thread(target=self._run, name="tray", daemon=True)
        self._thread.start()
        ready = self._ready.wait(3.0)
        return bool(ready and self._hwnd)

    def stop(self):
        self._stop_req = True
        if self._hwnd:
            user32.PostMessageW(self._hwnd, WM_CLOSE, 0, 0)
        if self._thread:
            self._thread.join(2.0)

    # ------------------------------------------------------------ 线程主体
    def _run(self):
        try:
            self._create_window()
        except Exception:
            self._ready.set()
            return
        self._ready.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _create_window(self):
        hinst = kernel32.GetModuleHandleW(None)
        try:
            # 托盘菜单是"点了就消失"还是"留住等选择"，取决于能否抢到前台。
            # 允许任意程序抢前台，否则 TrackPopupMenu 会立刻关闭。
            user32.AllowSetForegroundWindow(ctypes.c_uint(-1))
        except Exception:
            pass
        cls_name = f"YaesuCATTray_{id(self)}"

        def proc(hwnd, msg, wparam, lparam):
            try:
                if msg == WM_TRAY:
                    return self._on_tray(lparam)
                if msg == WM_CLOSE:
                    self._remove_icon()
                    user32.DestroyWindow(hwnd)
                    return 0
                if msg == WM_DESTROY:
                    user32.PostQuitMessage(0)
                    return 0
            except Exception:
                pass
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc = WNDPROC(proc)

        wc = WNDCLASSW()
        wc.style = 0
        wc.lpfnWndProc = self._wndproc
        wc.cbClsExtra = wc.cbWndExtra = 0
        wc.hInstance = hinst
        wc.hIcon = 0
        wc.hCursor = 0
        wc.hbrBackground = 0
        wc.lpszMenuName = None
        wc.lpszClassName = cls_name

        if not user32.RegisterClassW(ctypes.byref(wc)):
            err = ctypes.get_last_error()
            if err not in (1410,):            # 1410 = 类已注册
                raise OSError(f"RegisterClassW 失败：{err}")

        hwnd = user32.CreateWindowExW(WS_EX_TOOLWINDOW, cls_name, "YaesuCAT",
                                      0, 0, 0, 0, 0, None, None, hinst, None)
        if not hwnd:
            raise OSError(f"CreateWindowExW 失败：{ctypes.get_last_error()}")
        self._hwnd = hwnd
        self._add_icon()

    def _add_icon(self):
        size = user32.GetSystemMetrics(SM_CXSMICON) or 16
        if self.icon_path and __import__("os").path.exists(self.icon_path):
            self._hicon = user32.LoadImageW(None, self.icon_path, IMAGE_ICON,
                                            size, size, LR_LOADFROMFILE)
        nid = self._nid()
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = self._hicon or 0
        nid.szTip = self.tooltip[:127]
        self._added = bool(shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)))

    def _nid(self):
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = 1
        return nid

    def _remove_icon(self):
        try:
            if self._hwnd:
                shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid()))
        except Exception:
            pass
        if self._hicon:
            try:
                user32.DestroyIcon(self._hicon)
            except Exception:
                pass
            self._hicon = None

    # ------------------------------------------------------------ 事件
    def _on_tray(self, lparam):
        msg = lparam & 0xFFFF
        if msg in (WM_RBUTTONUP, 0x0207):        # 右键抬起 / 右键按下
            self._show_menu()
        elif msg == WM_LBUTTONDBLCLK:
            self.commands.put("show")
        elif msg == WM_LBUTTONUP:
            self.commands.put("show")
        return 0

    def _build_menu(self, st):
        """按快照构建菜单，返回 (hmenu, models, codes)。不弹出，可单测。"""
        menu = user32.CreatePopupMenu()
        models = st.get("models") or []
        codes = st.get("codes") or []

        def item(text, cmd_id=None, flags=MF_STRING, sub=None):
            if sub is not None:
                user32.AppendMenuW(menu, MF_POPUP | flags, int(sub), text)
            elif cmd_id is None:
                user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            else:
                user32.AppendMenuW(menu, flags, cmd_id, text)

        def submenu(build):
            h = user32.CreatePopupMenu()
            build(h)
            return h

        running = bool(st.get("running"))

        item("打开主窗口", ID_SHOW)
        item("停止接驳" if running else "启动接驳",
             ID_STOP if running else ID_START)
        item(None)

        def _models(h):
            for i, m in enumerate(models):
                f = MF_STRING | (MF_CHECKED if m == st.get("model") else 0)
                user32.AppendMenuW(h, f, ID_MODEL + i, m)
        item("电台机型", sub=submenu(_models))

        def _codes(h):
            for i, c in enumerate(codes):
                f = MF_STRING | (MF_CHECKED if c == st.get("code") else 0)
                user32.AppendMenuW(h, f, ID_CODE + i, c)
        item("ID", sub=submenu(_codes))

        item(None)
        item("关闭时留在托盘", ID_RESIDENT,
             MF_STRING | (MF_CHECKED if st.get("resident") else 0))
        item("开机自动启动", ID_AUTOSTART,
             MF_STRING | (MF_CHECKED if st.get("autostart") else 0))
        item("掉线自动重连", ID_RECONNECT,
             MF_STRING | (MF_CHECKED if st.get("reconnect") else 0))
        item("串口硬件流控", ID_RTS,
             MF_STRING | (MF_CHECKED if st.get("rts") else 0))
        item(None)
        item("退出", ID_QUIT)
        return menu, models, codes

    def _cmd_for(self, cmd, st, models, codes):
        """菜单 id -> 命令字符串（None 表示什么都不做）。"""
        if not cmd:
            return None
        if cmd == ID_QUIT:
            return "quit"
        if cmd == ID_SHOW:
            return "show"
        if cmd == ID_START:
            return "start"
        if cmd == ID_STOP:
            return "stop"
        if ID_MODEL <= cmd < ID_MODEL + 100:
            i = cmd - ID_MODEL
            return f"model:{models[i]}" if i < len(models) else None
        if ID_CODE <= cmd < ID_CODE + 100:
            i = cmd - ID_CODE
            return f"code:{codes[i]}" if i < len(codes) else None
        if cmd == ID_RESIDENT:
            return f"resident:{0 if st.get('resident') else 1}"
        if cmd == ID_AUTOSTART:
            return f"autostart:{0 if st.get('autostart') else 1}"
        if cmd == ID_RECONNECT:
            return f"reconnect:{0 if st.get('reconnect') else 1}"
        if cmd == ID_RTS:
            return f"rts:{0 if st.get('rts') else 1}"
        return None

    def _show_menu(self):
        st = {}
        try:
            st = self.state_provider() or {}
        except Exception:
            pass

        menu, models, codes = self._build_menu(st)

        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(self._hwnd)
        cmd = user32.TrackPopupMenu(menu, TPM_RETURNCMD | TPM_RIGHTBUTTON | TPM_NONOTIFY,
                                    pt.x, pt.y, 0, self._hwnd, None)
        user32.PostMessageW(self._hwnd, WM_NULL, 0, 0)
        user32.DestroyMenu(menu)

        command = self._cmd_for(cmd, st, models, codes)
        if command:
            self.commands.put(command)

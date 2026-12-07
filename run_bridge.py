#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
启动入口：Yaesu CAT 接驳器。

    python run_bridge.py            正常启动
    python run_bridge.py --tray     开机自启用：直接缩进托盘
    python run_bridge.py --demo     无硬件自检（内部仿真器对接）
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import tkinter  # noqa: F401
except ImportError:
    print("错误：当前 Python 未包含 tkinter，无法启动界面。")
    print("请安装带 tkinter 的官方 Python（Windows 版默认自带）。")
    sys.exit(1)


def _dpi_aware():
    """高分屏下不让系统把窗口拉糊。必须在创建任何窗口之前调用。"""
    if sys.platform != "win32":
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def main():
    args = set(sys.argv[1:])
    if "-h" in args or "--help" in args:
        print(__doc__)
        return 0

    _dpi_aware()

    from yaesu_bridge.gui import main as gui_main
    gui_main(hidden="--tray" in args, demo="--demo" in args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

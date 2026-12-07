# -*- coding: utf-8 -*-
"""
配置持久化 + 开机自启动。

配置放在 %APPDATA%\\YaesuCAT\\config.json（没有 APPDATA 时退回用户目录）。
写文件用"临时文件 + 替换"，避免断电时留下半个 JSON 把程序卡死在启动阶段。
"""

import json
import os
import sys
import tempfile

APP_KEY = "YaesuCAT"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "YaesuCATBridge"

DEFAULTS = {
    "port_a": "", "baud_a": "4800", "fmt_a": "8N2", "rts_a": False,
    "port_b": "", "baud_b": "38400", "fmt_b": "8N1", "rts_b": False,
    "model": "FTDX101MP", "code": "0101",
    "rts": False,               # 两侧串口是否用 RTS/CTS 硬件流控
    "resident": True,           # 关窗口后留在托盘
    "reconnect": True,          # 掉线自动重连
    "timeout_ms": 400,
    "ai_ms": 300,
    "geometry": "780x540",
}


def config_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, APP_KEY)
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        d = os.path.dirname(os.path.abspath(__file__))
    return d


def config_path():
    return os.path.join(config_dir(), "config.json")


def load():
    cfg = dict(DEFAULTS)
    try:
        with open(config_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            for k in DEFAULTS:
                if k in data:
                    cfg[k] = data[k]
    except Exception:
        pass
    return cfg


def save(cfg):
    try:
        path = config_path()
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({k: cfg.get(k, DEFAULTS[k]) for k in DEFAULTS},
                      f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- 开机自启
def _script_path():
    """run_bridge.py 的位置（包的上一级目录）。"""
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(here), "run_bridge.py")


def _launch_command():
    exe = sys.executable
    # python.exe -> pythonw.exe，避免开机时闪一个黑框
    if exe.lower().endswith("python.exe"):
        cand = exe[:-len("python.exe")] + "pythonw.exe"
        if os.path.exists(cand):
            exe = cand
    return f'"{exe}" "{_script_path()}" --tray'


def autostart_enabled():
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            try:
                winreg.QueryValueEx(k, RUN_NAME)
                return True
            except FileNotFoundError:
                return False
    except Exception:
        return False


def set_autostart(enable):
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                            winreg.KEY_SET_VALUE) as k:
            if enable:
                winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, _launch_command())
            else:
                try:
                    winreg.DeleteValue(k, RUN_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False

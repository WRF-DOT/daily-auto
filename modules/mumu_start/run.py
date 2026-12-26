# -*- coding: utf-8 -*-
"""启动 MuMu 模拟器实例并等待 Android / ADB 就绪（adb shell 可用且系统启动完成）。"""
import json
import socket
import subprocess
import time
from pathlib import Path

import winutil

CREATE_NO_WINDOW = 0x08000000


def _mumu_info(manager, index):
    r = subprocess.run([manager, "info", "-v", str(index)], capture_output=True, timeout=20,
                       creationflags=CREATE_NO_WINDOW)
    s = r.stdout.decode("utf-8", "ignore")
    i = s.find("{")
    if i < 0:
        raise RuntimeError(f"MuMuManager info 无输出: {s[:120]!r} {r.stderr[:120]!r}")
    return json.loads(s[i:])


def _port_open(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def _adb_path(manager):
    """优先用 nx_main\\adb.exe（MuMu 管理器同目录，和 MAA 用的一致）。"""
    for cand in (Path(manager).parent / "adb.exe",
                 Path(manager).parent.parent / "nx_main" / "adb.exe",
                 Path(manager).parent.parent / "shell" / "adb.exe"):
        if cand.exists():
            return str(cand)
    return None


def _adb_connect(adb, addr):
    """确保 adb server 里存在该 transport（新起的 adb server 可能只认出 emulator-5556）"""
    if not adb:
        return False
    try:
        r = subprocess.run([adb, "connect", addr], capture_output=True, timeout=8,
                           creationflags=CREATE_NO_WINDOW)
        out = (r.stdout + r.stderr).decode("utf-8", "ignore").lower()
        return "connected to" in out
    except Exception:
        return False


def _boot_completed(adb, addr):
    """adb shell 真能用且 sys.boot_completed=1 才算模拟器就绪。"""
    if not adb:
        return False
    try:
        r = subprocess.run([adb, "-s", addr, "shell", "getprop", "sys.boot_completed"],
                           capture_output=True, timeout=8, creationflags=CREATE_NO_WINDOW)
        out = r.stdout.decode("utf-8", "ignore").strip()
        return r.returncode == 0 and out.startswith("1")
    except Exception:
        return False


def run(ctx):
    manager = ctx.params["manager"]
    index = int(ctx.params["index"])
    port = int(ctx.params["port"])
    timeout = float(ctx.params["timeout"])
    addr = f"127.0.0.1:{port}"
    adb = _adb_path(manager)
    ctx.log(f"adb: {adb}")

    info = _mumu_info(manager, index)
    started = bool(info.get("is_android_started"))
    if started:
        ctx.log(f"实例 {index} 已在运行（Android 已启动）")
    else:
        ctx.log(f"MuMuManager.exe control -v {index} launch")
        r = subprocess.run([manager, "control", "-v", str(index), "launch"],
                           capture_output=True, timeout=30, creationflags=CREATE_NO_WINDOW)
        out = (r.stdout + r.stderr).decode("utf-8", "ignore").strip()
        if out:
            ctx.log(f"launch 返回: {out[:160]}")

    t0 = time.time()
    relaunched = False
    last_log = 0.0
    android = started_p = False
    booted = False
    while True:
        ctx.check_stop()
        try:
            info = _mumu_info(manager, index)
            android = bool(info.get("is_android_started"))
            started_p = bool(info.get("is_process_started"))
        except Exception as e:
            android = started_p = False
            if time.time() - last_log > 10:
                ctx.log(f"查询状态失败: {e}", "warn")
                last_log = time.time()
        port_ok = _port_open(port)
        # 只有 manager 说 android 起了、端口通、adb 里连得上、且 boot_completed=1 才算好
        if android and port_ok:
            if _adb_connect(adb, addr):
                booted = _boot_completed(adb, addr)
                if booted:
                    break
        # launch 后 25s 实例还没起来：多半是残留的 MuMuNxMain 卡死（launch 返回 errcode 0 但不动）→ 结束它重来
        if (not relaunched) and (not started_p) and (time.time() - t0 > 25):
            ctx.warn("launch 后 25s 实例仍未启动，疑似残留 MuMuNxMain 卡死，结束后重新 launch …")
            winutil.kill_process("MuMuNxMain.exe")
            ctx.sleep(3.0)
            r = subprocess.run([manager, "control", "-v", str(index), "launch"],
                               capture_output=True, timeout=30, creationflags=CREATE_NO_WINDOW)
            out = (r.stdout + r.stderr).decode("utf-8", "ignore").strip()
            ctx.log(f"重新 launch 返回: {out[:160]}")
            relaunched = True
            last_log = 0.0
        if time.time() - t0 > timeout:
            raise TimeoutError(
                f"等待 MuMu 实例 {index} 启动超时（{timeout:.0f}s）：process_started={started_p} "
                f"android={android} port={port_ok} boot_completed={booted}")
        if time.time() - last_log > 10:
            ctx.log(f"等待中… process_started={started_p} android={android} "
                    f"adb_port_ready={port_ok} boot_completed={booted}")
            last_log = time.time()
        ctx.sleep(2.0)

    ctx.ok(f"MuMu 实例 {index} 已就绪（Android 已启动、adb shell 可用，耗时 {time.time() - t0:.1f}s）")
    return ("done", f"实例 {index} 就绪")

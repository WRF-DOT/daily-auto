# -*- coding: utf-8 -*-
"""关闭 MuMu 实例并确认退出。"""
import json
import subprocess
import time

import winutil


def _mumu_info(manager, index):
    r = subprocess.run([manager, "info", "-v", str(index)], capture_output=True, timeout=20,
                       creationflags=0x08000000)
    s = r.stdout.decode("utf-8", "ignore")
    i = s.find("{")
    if i < 0:
        raise RuntimeError(f"MuMuManager info 无输出: {s[:120]!r}")
    return json.loads(s[i:])


def run(ctx):
    manager = ctx.params["manager"]
    index = int(ctx.params["index"])
    timeout = float(ctx.params["timeout"])

    winutil.kill_adb()

    info = _mumu_info(manager, index)
    if not info.get("is_process_started") and not info.get("is_android_started"):
        ctx.log("MuMu 实例本来就没在运行")
        return ("done", "无需关闭")

    ctx.log(f"MuMuManager.exe control -v {index} shutdown")
    r = subprocess.run([manager, "control", "-v", str(index), "shutdown"],
                       capture_output=True, timeout=30)
    out = (r.stdout + r.stderr).decode("utf-8", "ignore").strip()
    if out:
        ctx.log(f"shutdown 返回: {out[:160]}")

    t0 = time.time()
    while True:
        ctx.check_stop()
        try:
            info = _mumu_info(manager, index)
            started = bool(info.get("is_process_started"))
            android = bool(info.get("is_android_started"))
        except Exception:
            started, android = False, False
        if not started and not android:
            break
        if time.time() - t0 > timeout:
            raise TimeoutError(f"等待 MuMu 实例 {index} 退出超时（{timeout:.0f}s）")
        ctx.sleep(1.0)

    # 再确认模拟器主进程不在
    for name in ("MuMuPlayer.exe", "MuMuPlayerHeadless.exe", "MuMuVMMHeadless.exe"):
        if winutil.process_exists(name):
            ctx.log(f"发现残留 {name}，结束之")
            winutil.kill_process(name)
    ctx.ok(f"MuMu 实例 {index} 已关闭（{time.time() - t0:.1f}s）")
    return ("done", "MuMu 已关闭")

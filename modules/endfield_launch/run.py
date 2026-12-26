# -*- coding: utf-8 -*-
"""经官方启动器启动终末地，并点击进入游戏。"""
import subprocess
import time
from pathlib import Path

import winutil


def run(ctx):
    p = ctx.params
    launcher = p["launcher"]
    timeout = float(p["timeout"])
    title_wait = float(p["title_wait"])

    if winutil.process_exists("Endfield.exe"):
        ctx.log("检测到 Endfield.exe 已在运行，跳过启动")
        return ("done", "终末地已在运行")

    before = winutil.hwnd_set()
    ctx.log(f"启动启动器: {launcher}")
    subprocess.Popen([launcher], cwd=str(Path(launcher).parent))
    t0 = time.time()

    # 1) 等启动器主窗口
    win = None
    while time.time() - t0 < 90:
        ctx.check_stop()
        cands = [
            w for w in winutil.enum_windows()
            if w.hwnd not in before and w.visible and w.area >= 80_000
        ]
        if cands:
            win = max(cands, key=lambda w: w.area)
            break
        ctx.sleep(0.5)
    if win is None:
        return ("failed", "等待终末地启动器窗口超时")
    ctx.log(f"启动器窗口: {win.title!r} rect={win.rect}")
    ctx.sleep(2.0)  # 等界面完全绘制

    # 2) 点右下角「开始游戏」
    ctx.log("点击右下角「开始游戏」")
    x, y = winutil.click_rel(win.hwnd, float(p["start_btn_x"]), float(p["start_btn_y"]))
    ctx.log(f"已点击「开始游戏」@({x},{y})")

    # 3) 等 Endfield.exe 主窗口
    game = None
    last = 0.0
    while time.time() - t0 < timeout:
        ctx.check_stop()
        game = winutil.window_of_process("Endfield.exe", min_area=150_000)
        if game is not None:
            break
        if time.time() - last > 10:
            ctx.log("等待 Endfield.exe 主窗口出现 …")
            last = time.time()
        ctx.sleep(1.0)
    if game is None:
        return ("failed", f"等待终末地窗口超时（{timeout:.0f}s）；确认启动器是否弹出 UAC 或需要管理员权限")
    ctx.log(f"终末地窗口: {game.title!r} rect={game.rect}")

    # 4) 等加载完，标题画面点屏幕中心进入
    if p.get("title_click") == "否（手动）":
        ctx.log("已设置为手动：请在标题画面手动点击进入游戏")
        return ("done", "终末地已启动（标题画面由手动进入）")

    ctx.log(f"等待 {title_wait:.0f}s 让游戏加载到标题画面 …")
    ctx.sleep(title_wait)

    for i in range(2):
        ctx.check_stop()
        game = winutil.window_of_process("Endfield.exe", min_area=150_000) or game
        cx, cy = winutil.click_center(game.hwnd)
        ctx.log(f"点击画面中心进入游戏 #{i + 1} @({cx},{cy})")
        if i == 0:
            ctx.sleep(8.0)
    ctx.sleep(3.0)

    ctx.ok(f"终末地启动流程完成（总耗时 {time.time() - t0:.0f}s）")
    return ("done", "终末地已启动并尝试进入游戏")

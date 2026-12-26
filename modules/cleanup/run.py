# -*- coding: utf-8 -*-
"""收尾：关闭 MAAEnd / 终末地 / 启动器残留进程。"""
import time

import winutil


def run(ctx):
    names = [n.strip() for n in ctx.params["kill"].split(",") if n.strip()]
    killed = []
    for name in names:
        if winutil.process_exists(name):
            ctx.log(f"结束进程 {name}")
            winutil.kill_process(name)
            killed.append(name)
            time.sleep(0.5)

    time.sleep(2.0)
    remain = [n for n in names if winutil.process_exists(n)]
    if remain:
        ctx.warn("仍在运行: " + ", ".join(remain))
        return ("failed", "部分进程未退出: " + ", ".join(remain))
    ctx.ok("残留进程已全部关闭" + (f"（{', '.join(killed)}）" if killed else "（无残留）"))
    return ("done", "已关闭: " + (", ".join(killed) if killed else "无残留"))

# -*- coding: utf-8 -*-
"""明日方舟 + MAA：启动 MAA → 点 Link Start → 等队列全部任务完成 → 关 MAA、关方舟。"""
import subprocess
import time
from pathlib import Path

import winutil


class LogTail:
    """按字节偏移增量读日志，按行返回新增内容。"""

    def __init__(self, path):
        self.path = Path(path)
        self.offset = self.path.stat().st_size if self.path.exists() else 0
        self._pending = b""

    def lines(self):
        try:
            size = self.path.stat().st_size
        except FileNotFoundError:
            return []
        if size < self.offset:  # 日志被重建
            self.offset = 0
            self._pending = b""
        if size == self.offset:
            return []
        with open(self.path, "rb") as f:
            f.seek(self.offset)
            data = f.read()
        self.offset += len(data)
        buf = self._pending + data
        parts = buf.split(b"\n")
        self._pending = parts[-1]
        return [p.decode("utf-8", "ignore").rstrip("\r") for p in parts[:-1] if p.strip()]


def _short(line, n=150):
    return line if len(line) <= n else line[: n - 1] + "…"


def run(ctx):
    p = ctx.params
    exe = p["exe"]
    gui_log = p["gui_log"]
    timeout = float(p["timeout"])

    # 1) 清掉一切 adb，避免和 MAA 的 adb 打架
    if winutil.process_exists("adb.exe"):
        ctx.log("清理残留 adb 进程 …")
        winutil.kill_adb()
        time.sleep(1.0)

    # 2) MAA 已在跑就先关掉，保证干净启动
    if winutil.process_exists("MAA.exe"):
        ctx.warn("发现已有 MAA 进程，先关闭")
        winutil.kill_process("MAA.exe")
        time.sleep(1.5)

    # 3) 记录日志偏移并启动 MAA
    tail = LogTail(gui_log)
    ctx.log(f"启动 MAA: {exe}")
    proc = subprocess.Popen([exe], cwd=p.get("dir") or str(Path(exe).parent))

    # 4) 等窗口出现（MAA 启动时是最小化的，rect 在 -32000，不能按面积过滤！按标题前缀 MAA 认）
    t0 = time.time()
    win = None
    while time.time() - t0 < 90:
        ctx.check_stop()
        pids = set(winutil.pids_of("MAA.exe")) | {proc.pid}
        cands = [
            w for w in winutil.enum_windows()
            if w.pid in pids and w.title.startswith("MAA") and w.area > 5_000
        ]
        if cands:
            win = max(cands, key=lambda w: w.area)
            break
        if proc.poll() is not None:
            return ("failed", f"MAA 启动后立即退出（exit={proc.returncode}）")
        ctx.sleep(0.5)
    if win is None:
        return ("failed", "等待 MAA 窗口超时")
    ctx.log(f"MAA 窗口就绪: {win.title!r} rect={win.rect}")

    # 5) 等窗口布局稳定（刚启动时窗口会从 1200x900 长到 1200x1171，没长完就点会点空）
    win = _wait_stable(win, ctx, timeout=25.0, stable=2.0)
    ctx.log(f"MAA 窗口布局稳定: rect={win.rect}")

    # 5b) 关键：MAA 启动后要加载资源并做 10s 自检，期间界面被 InterruptLock 锁住，
    #     这 10s 内点「Link Start!」会被直接吞掉（gui.log 里连 LinkStart Enter 都没有）。
    #     所以点之前先盯 gui.log，等到 "InterruptLock: depth=0"（锁释放）再点。
    _wait_unlocked(ctx, tail, timeout=30.0)
    ctx.sleep(0.5)

    # 6) 还原窗口 → 点「Link Start!」→ 看日志有没有「开始任务/开始唤醒」；点空了就重点
    x, y = winutil.click_rel(win.hwnd, float(p["link_btn_x"]), float(p["link_btn_y"]))
    ctx.log(f"已点击 Link Start! @({x},{y})（第 1 次）")
    started = False
    last_click = time.time()
    attempts = 1
    pending = []
    t1 = time.time()
    while time.time() - t1 < 240:
        ctx.check_stop()
        for ln in tail.lines():
            pending.append(ln)
            if ("开始任务" in ln or "开始唤醒" in ln or "正在运行中" in ln) and not started:
                ctx.log("MAA: " + _short(ln))
                started = True
        if started:
            break
        # 18s 无反应 → 再点一次 Link Start（最多 4 次）
        if time.time() - last_click > 18 and attempts < 4:
            attempts += 1
            ctx.warn(f"点击后 18s 日志无反应，重新置顶再点 Link Start（第 {attempts} 次）")
            win = _wait_stable(win, ctx, timeout=10.0, stable=1.0)
            ctx.sleep(1.0)
            x, y = winutil.click_rel(win.hwnd, float(p["link_btn_x"]), float(p["link_btn_y"]))
            ctx.log(f"已点击 Link Start! @({x},{y})（第 {attempts} 次）")
            last_click = time.time()
        if proc.poll() is not None:
            return ("failed", f"MAA 进程已退出（exit={proc.returncode}）")
        ctx.sleep(0.8)
    if not started:
        return ("failed", "点击 Link Start 后 MAA 未开始任务（日志无「开始任务」）")

    # 7) 等队列全部完成（验证模式下 MAA 开始任务即视为完成，直接收尾）
    verify_only = p.get("confirm_mode") == "仅验证开始任务"
    t2 = time.time()
    done = False
    last_beat = 0.0

    def consume(ln):
        nonlocal done
        if "任务已全部完成" in ln:
            ctx.ok("MAA: 任务已全部完成！")
            done = True
            return
        if "开始任务:" in ln or "完成任务:" in ln:
            ctx.log("MAA: " + _short(ln))
        elif "正在运行中" in ln:
            ctx.log("MAA: " + _short(ln))
        elif any(k in ln for k in ("错误", "异常", "失败", "Error", "Exception")):
            ctx.warn("MAA: " + _short(ln))

    for ln in pending:
        consume(ln)
    if verify_only:
        ctx.ok("验证模式：MAA 已开始任务，直接收尾")
        done = True
    while not done and time.time() - t2 < timeout:
        ctx.check_stop()
        for ln in tail.lines():
            consume(ln)
        if done:
            break
        if proc.poll() is not None:
            return ("failed", f"MAA 进程提前退出（exit={proc.returncode}）")
        if time.time() - last_beat > 60:
            ctx.log(f"MAA 仍在执行 … 已等待 {time.time() - t2:.0f}s")
            last_beat = time.time()
        ctx.sleep(2.0)
    if not done:
        return ("failed", f"等待 MAA 完成任务超时（{timeout:.0f}s）")

    # 8) 关 MAA
    ctx.log("关闭 MAA …")
    try:
        proc.wait(timeout=3)
    except Exception:
        pass
    winutil.kill_process("MAA.exe")
    time.sleep(2.0)
    ctx.ok("MAA 已关闭")

    # 9) 强制停止明日方舟
    adb = p.get("adb_path")
    addr = p.get("address")
    pkg = p.get("package")
    if adb and addr and pkg:
        try:
            r = subprocess.run([adb, "-s", addr, "shell", "am", "force-stop", pkg],
                               capture_output=True, timeout=20, creationflags=0x08000000)
            out = (r.stdout + r.stderr).decode("utf-8", "ignore").strip()
            ctx.log(f"am force-stop {pkg}: {out[:120] or 'ok'}")
        except Exception as e:
            ctx.warn(f"force-stop 失败（不影响后续关 MuMu）: {e}")
    winutil.kill_adb()
    ctx.ok("adb 已清理")
    if verify_only:
        return ("done", f"MAA 已开始任务（验证模式，{time.time() - t2:.0f}s）")
    return ("done", f"明日方舟日常完成（MAA 耗时 {time.time() - t2:.0f}s）")

def _wait_unlocked(ctx, tail, timeout=30.0):
    """等 MAA 启动自检结束（gui.log 出现 InterruptLock: depth=0）。返回是否等到。

    踩坑：MAA 每次启动都会 LoadResource + 10s 自检（Timer wait time: 10），
    期间 RunningState 被 InterruptLock 锁住，点 Link Start 会被吞掉（日志无 LinkStart Enter）。
    """
    import time as _t
    t0 = _t.time()
    locked = False
    while _t.time() - t0 < timeout:
        ctx.check_stop()
        for ln in tail.lines():
            if "InterruptLock: depth=1" in ln:
                locked = True
            elif "InterruptLock: depth=0" in ln and locked:
                ctx.log(f"MAA 自检完成，可以点 Link Start（启动后 {_t.time() - t0:.0f}s）")
                return True
        ctx.sleep(0.3)
    ctx.warn(f"等待 MAA 自检释放超时（{timeout:.0f}s），直接尝试点击")
    return False


def _wait_stable(win, ctx, timeout=20.0, stable=1.5):
    """等目标窗口的 rect 连续 stable 秒不变（防止窗口还在长/动画时点空）。

    注意：MAA 启动时是最小化状态，最小化窗口的 rect 是 (-32000,...)，直接拿来按比例算坐标会点到屏幕外。
    所以先恢复窗口，再量尺寸；中途若又被最小化也重新恢复。
    """
    import time as _t
    winutil.restore(win.hwnd)
    deadline = _t.time() + timeout
    last = None
    since = _t.time()
    while _t.time() < deadline:
        ctx.check_stop()
        ws = [w for w in winutil.enum_windows() if w.hwnd == win.hwnd]
        if not ws:
            return win
        w = ws[0]
        if winutil.user32.IsIconic(w.hwnd) or w.rect[0] <= -30000:
            winutil.restore(w.hwnd)
            last = None
            since = _t.time()
            ctx.sleep(0.3)
            continue
        if w.rect != last:
            last = w.rect
            since = _t.time()
        elif _t.time() - since >= stable:
            winutil.activate(w.hwnd)
            return w
        ctx.sleep(0.3)
    return win

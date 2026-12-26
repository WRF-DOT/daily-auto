# -*- coding: utf-8 -*-
"""MAAEnd：启动 → 点「开始任务」→ 等 16 个任务全部完成（tasks-completed）。"""
import re
import subprocess
import time
from pathlib import Path

import winutil

_LOG_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-\d+\.log$")


class NewestLogTail:
    """跟踪 debug 目录里新产生的 MaaEnd 主日志（YYYY-MM-DD-N.log），增量读行。"""

    def __init__(self, debug_dir: Path, started_at: float):
        self.dir = Path(debug_dir)
        self.started_at = started_at
        self.initial_sizes = {}
        if self.dir.exists():
            for f in self.dir.glob("*.log"):
                if _LOG_RE.match(f.name):
                    self.initial_sizes[f.name] = f.stat().st_size
        self.cur = None
        self.offset = 0
        self._pending = b""

    def _newest(self):
        if not self.dir.exists():
            return None
        cands = []
        for f in self.dir.glob("*.log"):
            if not _LOG_RE.match(f.name):
                continue
            try:
                st = f.stat()
            except FileNotFoundError:
                continue
            if st.st_mtime >= self.started_at - 2:
                cands.append(f)
        return max(cands, key=lambda f: f.stat().st_mtime) if cands else None

    def lines(self):
        f = self._newest()
        if f is None:
            return []
        if self.cur != f.name:
            self.cur = f.name
            self.offset = self.initial_sizes.get(f.name, 0)
            self._pending = b""
        try:
            size = f.stat().st_size
        except FileNotFoundError:
            return []
        if size < self.offset:
            self.offset = 0
            self._pending = b""
        if size == self.offset:
            return []
        with open(f, "rb") as fh:
            fh.seek(self.offset)
            data = fh.read()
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
    mdir = Path(p.get("dir") or str(Path(exe).parent))
    timeout = float(p["timeout"])
    debug_dir = mdir / "debug"

    if winutil.process_exists("MaaEnd.exe"):
        ctx.warn("发现已有 MaaEnd 进程，先关闭")
        winutil.kill_process("MaaEnd.exe")
        time.sleep(2.0)

    started_at = time.time()
    ctx.log(f"启动 MaaEnd: {exe}")
    proc = subprocess.Popen([exe], cwd=str(mdir))

    # 1) 等「主窗口」出现：MaaEnd 启动瞬间先冒出一个 22x22 的辅助小窗（标题为空），
    #    必须按面积过滤掉，等到真正的 Tauri 主窗口（约 1500x980）为止。
    MIN_AREA = 150_000
    win = None
    t0 = time.time()
    while time.time() - t0 < 120:
        ctx.check_stop()
        pids = set(winutil.pids_of("MaaEnd.exe")) | {proc.pid}
        cands = [
            w for w in winutil.enum_windows()
            if w.pid in pids and w.visible and w.area >= MIN_AREA
        ]
        if cands:
            win = max(cands, key=lambda w: w.area)
            break
        # 主窗口可能已创建但还藏着（不可见）→ 主动 ShowWindow 让它露出来
        hidden = [
            w for w in winutil.enum_windows()
            if w.pid in pids and w.area >= MIN_AREA and w.title.startswith("MaaEnd")
        ]
        if hidden:
            h = max(hidden, key=lambda w: w.area)
            ctx.log(f"发现隐藏的 MaaEnd 主窗口（{h.title!r} {h.rect}），主动显示它")
            winutil.user32.ShowWindow(h.hwnd, 5)  # SW_SHOW
            win = h
            break
        if proc.poll() is not None:
            return ("failed", f"MaaEnd 启动后立即退出（exit={proc.returncode}）")
        ctx.sleep(0.5)
    if win is None:
        return ("failed", "等待 MaaEnd 主窗口超时（120s 内没出现大窗口）")
    ctx.log(f"主窗口出现: {win.title!r} cls={win.cls!r} pid={win.pid} rect={win.rect}，等 5s 让它完成初始化 …")

    # 1b) MaaEnd 起手约 5 秒内会把终末地置顶、自己卡在下面：等 5s → 等可见稳定 → 置顶到最上层
    ctx.sleep(5.0)
    rdy = winutil.wait_window_ready(win.hwnd, timeout=60.0, cancel=ctx.check_stop)
    if rdy is None:
        return ("failed", "MaaEnd 主窗口一直未就绪（等待就绪超时）")
    for i in range(3):
        ctx.check_stop()
        if winutil.activate(rdy.hwnd):
            break
        ctx.warn(f"第 {i + 1} 次置顶未确认成功，重试 …")
        ctx.sleep(1.0)
    fg = winutil.user32.GetForegroundWindow()
    ctx.log(f"MaaEnd 窗口就绪并置顶: {rdy.title!r} rect={rdy.rect} (前台={winutil.title_of(fg)!r})")
    ctx.sleep(2.0)  # 再给 WebView 一点渲染时间

    # 3) 日志尾随（放在点击之前建立，用于确认点击是否生效）
    tail = NewestLogTail(debug_dir, started_at)
    progress = 0
    seen_file = None
    state = {"done": False}

    def consume(ln):
        nonlocal progress, seen_file
        if tail.cur and tail.cur != seen_file:
            seen_file = tail.cur
            ctx.log(f"监控日志: debug/{seen_file}")
        if "tasks-completed" in ln:
            ctx.ok("收到 tasks-completed：全部任务完成！")
            state["done"] = True
        elif "预任务" in ln and ("退出码" in ln or "失败" in ln):
            if "失败" in ln or ("退出码: 0" not in ln and "退出码:0" not in ln):
                ctx.err("MaaEnd: " + _short(ln))
                raise RuntimeError("MaaEnd 预任务失败：" + _short(ln, 100))
            ctx.log("MaaEnd: " + _short(ln))
        elif "启动任务, 实例" in ln or "任务已提交" in ln or "开始执行任务" in ln:
            ctx.log("MaaEnd: " + _short(ln))
        elif "kind: task-progress" in ln:
            progress += 1
            if progress == 1:
                ctx.log("任务进度开始更新（首条 task-progress）")
            elif progress % 4 == 0:
                ctx.log(f"任务进度更新中 …（已收到 {progress} 条进度事件）")
        elif " ERROR " in ln:
            ctx.warn("MaaEnd: " + _short(ln))

    # 2) 点「开始任务」；点完看日志是否有反应，没反应就重新置顶再点（防 UI 还没画好）
    pending = []
    confirmed = False
    for attempt in range(1, 5):
        ctx.check_stop()
        winutil.activate(rdy.hwnd)
        ctx.sleep(0.8)
        x, y = winutil.click_rel(rdy.hwnd, float(p["start_btn_x"]), float(p["start_btn_y"]))
        ctx.log(f"已点击「开始任务」@({x},{y})（第 {attempt} 次）")
        c0 = time.time()
        while time.time() - c0 < 25:
            ctx.check_stop()
            for ln in tail.lines():
                pending.append(ln)
                if any(k in ln for k in ("预任务", "任务已提交", "启动任务", "task-progress", "tasks-completed")):
                    confirmed = True
            if confirmed:
                break
            ctx.sleep(1.0)
        if confirmed:
            ctx.log("MaaEnd 已开始响应（日志出现任务提交/预任务记录）")
            break
        ctx.warn(f"点击后 25s 内日志无反应，重新置顶窗口再点（第 {attempt} 次）")
        ctx.sleep(3.0)
    if not confirmed:
        return ("failed", "点击「开始任务」后 MaaEnd 无响应（预任务未开始）")

    # 4) 盯日志直到 tasks-completed
    t1 = time.time()
    last_beat = 0.0
    for ln in pending:
        consume(ln)

    # 「仅验证开始任务」模式（测试用）：只要日志出现任务提交就视为本步完成，不等 16 个任务跑完
    if str(p.get("confirm_mode", "等待全部任务完成")).startswith("仅验证"):
        def _submitted(ln):
            return ("任务已提交" in ln) or ("启动任务, 实例" in ln) or ("tasks-completed" in ln)
        submitted = any(_submitted(ln) for ln in pending) or state["done"]
        tv = time.time()
        while not submitted and time.time() - tv < 180:
            ctx.check_stop()
            for ln in tail.lines():
                consume(ln)
                if _submitted(ln):
                    submitted = True
            if state["done"]:
                submitted = True
            if submitted:
                break
            if proc.poll() is not None:
                return ("failed", f"MaaEnd 进程提前退出（exit={proc.returncode}）")
            ctx.sleep(1.0)
        if not submitted:
            return ("failed", "已点击开始任务，但 180s 内未看到任务提交（预任务可能卡住）")
        ctx.ok("MaaEnd 已提交任务（仅验证启动模式：本步视为完成）")
        return ("done", "MaaEnd 已开始任务（验证模式）")

    while not state["done"] and time.time() - t1 < timeout:
        ctx.check_stop()
        for ln in tail.lines():
            consume(ln)
        if state["done"]:
            break
        if proc.poll() is not None:
            return ("failed", f"MaaEnd 进程提前退出（exit={proc.returncode}）")
        if time.time() - last_beat > 120:
            ctx.log(f"MaaEnd 仍在执行 … 已等待 {time.time() - t1:.0f}s（进度事件 {progress} 条）")
            last_beat = time.time()
        ctx.sleep(3.0)
    if not state["done"]:
        return ("failed", f"等待 MaaEnd 完成任务超时（{timeout:.0f}s）")

    ctx.ok(f"MAAEnd 全部任务完成，耗时 {(time.time() - t1) / 60:.1f} 分钟")
    return ("done", f"MAAEnd 日常完成（{(time.time() - t1) / 60:.1f} 分钟）")

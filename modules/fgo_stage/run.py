# -*- coding: utf-8 -*-
"""FGO 刷关卡（导航进关卡 → 启动 BBC → 等「脚本停止！」→ 关闭 BBC / FGO）。

关卡来自 fgo_common/stages.json（GUI「指定关卡」下拉框同源）。
confirm_mode:
    等待 BBC 完成（默认）—— 进入助战/战斗后启 BBC，等弹窗（正文含 stages.json 的 ok_texts 即算完成），再关 BBC 和 FGO
    仅验证选关        —— 走到关卡确认弹窗（不点「任务开始」、不耗体力）就关 FGO 结束

BBC 等待阶段只枚取窗口标题（不截图），每 60s 播报一次进度。
"""
import ctypes
import subprocess
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import winutil
from fgo_kit import FgoSession, missing_stage_nodes, stage_by_name

FAIL = "失败_关闭FGO"
NO_DRUG = "步骤_道具不足提示"   # 点中关卡后游戏弹「挑战该任务所需 风暴罐 不足」弹窗（btn_close_ok.png）
POLL_INTERVAL = 5.0   # 秒；只叫 EnumWindows 看标题，零截图
HEARTBEAT = 60.0      # 秒；日志心跳间隔
HERE = Path(__file__).resolve().parent


# ---------------------------------------------------------------- 图像匹配（BBC 开始按钮）
def _ncc_find(img, tpl, thresh=0.85):
    """在 PIL 图像里做 NCC 模板匹配，返回 (score, cx, cy)；低于阈值 cx/cy 为 None。"""
    import numpy as np

    S = np.asarray(img.convert("RGB"), dtype=np.float64)
    T = np.asarray(tpl.convert("RGB"), dtype=np.float64)
    H, W, _ = S.shape
    h, w, _ = T.shape
    if H < h or W < w:
        return -1.0, None, None
    t = T - T.mean(axis=(0, 1), keepdims=True)
    tn = float(np.sqrt((t * t).sum()))
    num = np.zeros((H - h + 1, W - w + 1), np.float64)
    ssq = np.zeros_like(num)
    n = h * w
    for c in range(3):
        Sc = S[:, :, c]
        tc = t[:, :, c]
        f = np.fft.rfft2(Sc)
        g = np.fft.rfft2(tc[::-1, ::-1], s=(H, W))
        num += np.fft.irfft2(f * g, s=(H, W))[h - 1:H, w - 1:W]
        s1 = np.pad(Sc, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
        s2 = np.pad(Sc * Sc, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
        wsum = s1[h:, w:] - s1[:-h, w:] - s1[h:, :-w] + s1[:-h, :-w]
        wsq = s2[h:, w:] - s2[:-h, w:] - s2[h:, :-w] + s2[:-h, :-w]
        ssq += np.maximum(wsq - wsum * wsum / n, 0.0)
    denom = np.sqrt(ssq) * tn
    r = np.where(denom > 1e-6, num / np.maximum(denom, 1e-6), -1.0)
    idx = int(np.argmax(r))
    y, x = divmod(idx, r.shape[1])
    sc = float(r[y, x])
    if sc < thresh:
        return sc, None, None
    return sc, x + w // 2, y + h // 2


# ---------------------------------------------------------------- Win32 小工具
def _window_texts(hwnd):
    """枚举某窗口的所有子控件文本（messagebox 的正文/按钮都在子控件里）。"""
    user32 = winutil.user32
    texts = []

    PROC = ctypes.WINFUNCTYPE(ctypes.wintypes.BOOL, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
    try:
        user32.EnumChildWindows.argtypes = [ctypes.c_void_p, PROC, ctypes.c_void_p]
        user32.EnumChildWindows.restype = ctypes.c_bool
    except Exception:
        pass

    def cb(h, _l):
        buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(h, buf, 512)
        s = buf.value.strip()
        if s:
            texts.append(s)
        return True

    user32.EnumChildWindows(hwnd, PROC(cb), 0)
    return texts


def _cursor_pos():
    pt = ctypes.wintypes.POINT()
    winutil.user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def _safe_click(hwnd, sx, sy):
    """点窗口的屏幕坐标 (sx, sy)：鼠标能动就真点；动不了（如 MuMu 前台锁鼠标）就把鼠标消息投递给窗口。"""
    u = winutil.user32
    u.SetCursorPos(int(sx), int(sy))
    time.sleep(0.12)
    px, py = _cursor_pos()
    if abs(px - sx) <= 4 and abs(py - sy) <= 4:
        u.mouse_event(2, 0, 0, 0, 0)  # LEFTDOWN
        time.sleep(0.06)
        u.mouse_event(4, 0, 0, 0, 0)  # LEFTUP
        return "mouse"
    pt = ctypes.wintypes.POINT(int(sx), int(sy))
    u.ScreenToClient(hwnd, ctypes.byref(pt))
    lp = ((pt.y & 0xFFFF) << 16) | (pt.x & 0xFFFF)
    u.PostMessageW.argtypes = [ctypes.wintypes.HWND, ctypes.c_uint, ctypes.wintypes.WPARAM, ctypes.wintypes.LPARAM]
    u.PostMessageW.restype = ctypes.c_bool
    u.PostMessageW(hwnd, 0x0200, 0, lp)  # WM_MOUSEMOVE
    time.sleep(0.1)
    u.PostMessageW(hwnd, 0x0201, 1, lp)  # WM_LBUTTONDOWN
    time.sleep(0.12)
    u.PostMessageW(hwnd, 0x0202, 0, lp)  # WM_LBUTTONUP
    return "post"


def _click_dialog_ok(hwnd):
    """点弹窗上的确定/OK 按钮：找标准按钮子控件，鼠标不可用就直接 BM_CLICK。"""
    user32 = winutil.user32
    hit = []

    PROC = ctypes.WINFUNCTYPE(ctypes.wintypes.BOOL, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
    try:
        user32.EnumChildWindows.argtypes = [ctypes.c_void_p, PROC, ctypes.c_void_p]
        user32.EnumChildWindows.restype = ctypes.c_bool
    except Exception:
        pass

    def cb(h, _l):
        buf = ctypes.create_unicode_buffer(128)
        user32.GetWindowTextW(h, buf, 128)
        if buf.value.strip() in ("确定", "OK", "是(&Y)", "&确定"):
            hit.append(h)
            return False
        return True

    user32.EnumChildWindows(hwnd, PROC(cb), 0)
    if hit:
        r = winutil.get_rect(hit[0])
        how = _safe_click(hit[0], (r[0] + r[2]) // 2, (r[1] + r[3]) // 2)
        time.sleep(0.4)
        if not user32.IsWindow(hwnd):
            return how
        # 鼠标消息没生效 → 直接给按钮发 BM_CLICK（标准对话框按钮都认，不受前台/鼠标锁影响）
        user32.SendMessageW.argtypes = [ctypes.wintypes.HWND, ctypes.c_uint, ctypes.wintypes.WPARAM, ctypes.wintypes.LPARAM]
        user32.SendMessageW.restype = ctypes.c_ssize_t
        user32.SendMessageW(hit[0], 0x00F5, 0, 0)  # BM_CLICK
        time.sleep(0.4)
        return "bm_click"
    r = winutil.get_rect(hwnd)
    return "ratio-" + _safe_click(hwnd, int(r[0] + (r[2] - r[0]) * 0.86), int(r[1] + (r[3] - r[1]) * 0.84))


# ---------------------------------------------------------------- BBC 控制
def _ensure_onscreen(hwnd):
    """窗口有一部分落在屏幕外就挪回可见区域（BBC 会记住上次位置，可能在 1920x1080 之外）。"""
    r = winutil.get_rect(hwnd)
    w, h = r[2] - r[0], r[3] - r[1]
    if w <= 0 or h <= 0:
        return r
    u = winutil.user32
    sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    x, y = r[0], r[1]
    if x < 0 or x + w > sw:
        x = max(0, (sw - w) // 2)
    if y < 0 or y + h > sh:
        y = max(0, (sh - h) // 2)
    if (x, y) != (r[0], r[1]):
        u.SetWindowPos(hwnd, 0, int(x), int(y), 0, 0, 0x0001 | 0x0004 | 0x0010)  # NOSIZE|NOZORDER|NOACTIVATE
        time.sleep(0.4)
        r = winutil.get_rect(hwnd)
    return r


def _start_bbc(ctx, exe, cwd):
    """启动 BBC 并等到主窗口出现（自动处理免责声明弹窗）。返回 (proc, main_window)。"""
    exe_path = Path(str(exe))
    if not exe_path.exists():
        raise RuntimeError(f"找不到 BBC 程序: {exe}")
    if winutil.process_exists("BBchannel.exe"):
        ctx.warn("检测到残留的 BBchannel.exe，先结束再重新启动")
        winutil.kill_process("BBchannel.exe")
        ctx.sleep(1.5)

    if exe_path.suffix.lower() == ".exe":
        cmd = [str(exe_path)]
    else:
        cmd = ["cmd", "/c", str(exe_path)]
    proc = subprocess.Popen(cmd, cwd=str(cwd or exe_path.parent))
    ctx.log(f"已启动 BBC（pid {proc.pid}）")

    deadline = time.time() + 90
    main = None
    main_since = None
    while time.time() < deadline:
        ctx.check_stop()
        wins = [w for w in winutil.enum_windows() if w.visible and w.pid == proc.pid]
        # 「免责声明！」弹窗：不点确定 BBC 不会响应「开始」，务必先处理
        disc = [w for w in wins if w.cls == "#32770" and "声明" in (w.title or "")]
        if disc:
            how = _click_dialog_ok(disc[0].hwnd)
            ctx.log(f"出现「{disc[0].title}」弹窗，已点确定（{how}）")
            ctx.sleep(1.2)
            main = None
            main_since = None
            continue
        if main is None:
            mains = [w for w in wins if w.cls == "TkTopLevel" and "BBchannel" in (w.title or "") and w.area > 50_000]
            if mains:
                main = max(mains, key=lambda w: w.area)
                main_since = time.time()
                ctx.log(f"BBC 主窗口已就绪: {main.title!r} rect={main.rect}")
                continue
        if main is not None and (time.time() - main_since) >= 2.5:
            r = _ensure_onscreen(main.hwnd)
            if tuple(r) != tuple(main.rect):
                ctx.log(f"BBC 窗口超出屏幕，已挪到 {r}")
            return proc, main
        bad = [w for w in wins if w.cls == "#32770" and w.title and w.area > 2000]
        if bad:
            text = " | ".join(_window_texts(bad[0].hwnd))
            raise RuntimeError(f"BBC 启动时出现异常弹窗「{bad[0].title}」：{text}")
        ctx.sleep(0.4)
    raise RuntimeError("等待 BBC 主窗口超时（90s）")


def _bring_front(hwnd):
    """把窗口带到前台但不点鼠标（winutil.activate 兜底会点标题栏，鼠标被 MuMu 锁住时会误点游戏）。"""
    u = winutil.user32
    k = ctypes.windll.kernel32
    if u.GetForegroundWindow() == hwnd:
        return True
    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, 9)
        time.sleep(0.3)
    cur = k.GetCurrentThreadId()
    fg = u.GetForegroundWindow()
    tids = {u.GetWindowThreadProcessId(fg, None) if fg else 0, u.GetWindowThreadProcessId(hwnd, None)}
    for tid in tids:
        if tid and tid != cur:
            u.AttachThreadInput(cur, tid, True)
    try:
        u.BringWindowToTop(hwnd)
        u.SetForegroundWindow(hwnd)
        u.SetFocus(hwnd)
    finally:
        for tid in tids:
            if tid and tid != cur:
                u.AttachThreadInput(cur, tid, False)
    time.sleep(0.3)
    return u.GetForegroundWindow() == hwnd


def _img_diff(a, b):
    import numpy as np

    A = np.asarray(a.convert("RGB"), dtype=np.int16)
    B = np.asarray(b.convert("RGB"), dtype=np.int16)
    if A.shape != B.shape:
        return 999.0
    return float(np.abs(A - B).mean())


def _click_bbc_start(ctx, hwnd):
    """置顶 BBC 主窗口并点圆形「开始」按钮：截窗口做模板匹配定位，失败退回相对坐标。

    点完对比 BBC 窗口截图有无变化来确认点中；没变化就换点击方式重试。
    """
    from PIL import Image, ImageGrab

    tpl = Image.open(HERE / "assets" / "bbc_start_btn.png")
    for attempt in range(1, 4):
        _ensure_onscreen(hwnd)
        fg_ok = _bring_front(hwnd)
        ctx.sleep(0.8)
        rect = winutil.get_rect(hwnd)
        img = ImageGrab.grab(bbox=rect)
        sc, cx, cy = _ncc_find(img, tpl, thresh=0.85)
        if cx is not None:
            sx, sy = rect[0] + cx, rect[1] + cy
            ctx.log(f"BBC「开始」按钮匹配: score={sc:.3f} @窗口内({cx},{cy})")
        else:
            sx = int(rect[0] + (rect[2] - rect[0]) * 0.4872)
            sy = int(rect[1] + (rect[3] - rect[1]) * 0.8867)
            ctx.log(f"BBC「开始」按钮未匹配(score={sc:.3f})，按相对坐标点 ({sx},{sy})")
        how = _safe_click(hwnd, sx, sy)
        ctx.log(f"点 BBC「开始」→ 屏幕({sx},{sy})，方式={how}，前台={fg_ok}（第 {attempt} 次）")
        ctx.sleep(1.5)
        now = ImageGrab.grab(bbox=winutil.get_rect(hwnd))
        d = _img_diff(img, now)
        if d >= 0.5:
            ctx.log(f"BBC 窗口画面已变化（diff={d:.2f}），已点中「开始」")
            return True
        ctx.warn(f"点完 BBC 画面没变化（diff={d:.2f}），换方式重试")
    return False


def _wait_bbc_done(ctx, pid, timeout):
    """等「脚本停止！」弹窗（或超时/窗口消失）。只查窗口标题，不截图。

    返回 (kind, text, waited)：kind ∈ dialog / gone / timeout
    """
    t0 = time.time()
    last_beat = t0
    while True:
        ctx.check_stop()
        wins = winutil.enum_windows()
        dlgs = [w for w in wins if w.pid == pid and "脚本停止" in (w.title or "")]
        if dlgs:
            text = " ".join(_window_texts(dlgs[0].hwnd))
            return "dialog", text, time.time() - t0
        if not any(w.pid == pid for w in wins) and time.time() - t0 > 8:
            return "gone", "BBC 窗口消失（进程可能已退出）", time.time() - t0
        if time.time() - t0 > timeout:
            return "timeout", f"等待超过 {timeout:.0f}s", time.time() - t0
        if time.time() - last_beat >= HEARTBEAT:
            last_beat = time.time()
            ctx.log(f"BBC 运行中，已等待 {int(time.time() - t0)}s（上限 {timeout:.0f}s）…")
        ctx.sleep(POLL_INTERVAL)


def _close_bbc(ctx, pid):
    try:
        winutil.kill_pid(pid)
        ctx.sleep(1.0)
        if winutil.process_exists("BBchannel.exe"):
            winutil.kill_process("BBchannel.exe")
        ctx.log(f"已关闭 BBC（pid {pid}）")
    except Exception as e:
        ctx.warn(f"关闭 BBC 失败: {e}")


# ---------------------------------------------------------------- 模块入口
def run(ctx):
    p = ctx.params
    mode = p.get("confirm_mode", "等待 BBC 完成")
    stage = stage_by_name(p.get("stage", "剑冠位战"))
    miss_nodes = missing_stage_nodes(stage)
    if miss_nodes:
        return ("failed", f"关卡「{stage.get('name')}」在 stages.json 里引用了不存在的节点：{', '.join(miss_nodes)}")

    session = FgoSession(ctx)
    # 关卡自己的节点覆盖（职阶卡片模板 / 目标关卡模板 / 是否上滑找关等，见 stages.json 的 overrides）
    override = {k: dict(v) for k, v in (stage.get("overrides") or {}).items()}
    goal = stage["goal_node"]
    if mode == "仅验证选关":
        override.setdefault(stage["confirm_node"], {})["next"] = []
        goal = stage["confirm_node"]
        ctx.log("确认模式：仅验证选关（走到确认弹窗即止，不点任务开始、不消耗体力）")

    ok, err = session.connect()
    if not ok:
        return ("failed", err)

    ctx.log(f"关卡：{stage['name']} —— {stage.get('desc', '')}")
    job_ok, names, elapsed = session.run(stage["entry"], pipeline_override=override or None)
    hit_goal = goal in names
    hit_fail = FAIL in names
    hit_nodrug = NO_DRUG in names

    if not (job_ok and not hit_fail and (hit_goal or (mode == "仅验证选关" and hit_nodrug))):
        ctx.err(f"关卡导航失败，耗时 {elapsed:.1f}s")
        if hit_nodrug:
            ctx.err("关卡所需道具不足（风暴罐 / 白纸次数为 0）：目标关卡已点中，但游戏弹「挑战该任务所需风暴罐不足」，进不了确认弹窗")
        if names:
            ctx.log("经过节点: " + " -> ".join(names))
        try:
            session.close_app()
            ctx.log("已关闭 FGO 收尾")
        except Exception as e:
            ctx.warn(f"收尾失败: {e}")
        ctx.log(f"调试日志: {session.debug_log}")
        return ("failed", f"导航到「{stage['name']}」失败（见日志）")

    if hit_nodrug:
        ctx.ok(f"已点中「{stage['name']}」目标关卡（游戏提示风暴罐/白纸不足；{elapsed:.1f}s）")
    else:
        ctx.ok(f"已到达「{stage['name']}」关卡准备界面（{elapsed:.1f}s）")
    if mode == "仅验证选关":
        if names:
            ctx.log("经过节点: " + " -> ".join(names))
        try:
            session.close_app()
            ctx.log("已关闭 FGO")
        except Exception as e:
            ctx.warn(f"关闭 FGO 失败: {e}")
        if hit_nodrug:
            return ("done", f"选关验证通过（{elapsed:.1f}s，道具不足未进确认弹窗，未消耗体力）")
        return ("done", f"选关验证通过（{elapsed:.1f}s，未消耗体力）")
    if hit_nodrug:
        return ("failed", "道具不足（风暴罐 / 白纸次数为 0），无法进入关卡（见日志）")

    # ---- 启动 BBC，等它刷完
    bbc_pid = None
    try:
        _proc, main = _start_bbc(ctx, p.get("bbc_exe"), p.get("bbc_cwd"))
        bbc_pid = main.pid
        ctx.sleep(2.0)  # 给 BBC 一点时间连上 MuMuApi
        _click_bbc_start(ctx, main.hwnd)
        ctx.log("已点 BBC「开始」；等待「脚本停止！」弹窗（每 60s 播报一次，只查窗口标题不截图）…")
        res, text, waited = _wait_bbc_done(ctx, bbc_pid, float(p.get("timeout", 10800)))
    except BaseException:
        if bbc_pid:
            _close_bbc(ctx, bbc_pid)
        try:
            session.close_app()
            ctx.log("已关闭 FGO")
        except Exception:
            pass
        raise

    _close_bbc(ctx, bbc_pid)
    try:
        session.close_app()
        ctx.log("已关闭 FGO")
    except Exception as e:
        ctx.warn(f"关闭 FGO 失败: {e}")

    ok_texts = stage.get("ok_texts") or ["已完成"]
    if res == "dialog" and any(k in text for k in ok_texts):
        ctx.ok(f"BBC 弹窗：{text}（等待 {waited:.0f}s）")
        return ("done", f"{stage['name']} 完成（BBC 用时 {waited:.0f}s）")
    ctx.err(f"BBC 未正常完成：{res} {text}（等待 {waited:.0f}s）")
    return ("failed", f"BBC 未完成（{res}）")

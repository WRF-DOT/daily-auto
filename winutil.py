# -*- coding: utf-8 -*-
"""Win32 窗口 / 鼠标 / 进程小工具（DPI-aware）。

只依赖标准库 + ctypes。所有坐标都是物理像素。
"""
import ctypes
import subprocess
import time
from ctypes import wintypes

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
try:
    user32.SetProcessDPIAware()
except Exception:
    pass

# 必须声明 argtypes/restype：否则 64 位下默认按 c_int 传参，
# GetWindowTextW / GetClassNameW 会静默失败返回空串（曾导致按标题找窗口全失效）
_HWND = ctypes.c_void_p
_DWORD = ctypes.c_uint32
user32.GetWindowTextLengthW.argtypes = [_HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [_HWND, ctypes.c_wchar_p, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetClassNameW.argtypes = [_HWND, ctypes.c_wchar_p, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.IsWindowVisible.argtypes = [_HWND]
user32.IsWindowVisible.restype = ctypes.c_bool
user32.IsIconic.argtypes = [_HWND]
user32.IsIconic.restype = ctypes.c_bool
user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = _HWND
user32.SetForegroundWindow.argtypes = [_HWND]
user32.SetForegroundWindow.restype = ctypes.c_bool
user32.BringWindowToTop.argtypes = [_HWND]
user32.BringWindowToTop.restype = ctypes.c_bool
user32.SetFocus.argtypes = [_HWND]
user32.SetFocus.restype = _HWND
user32.ShowWindow.argtypes = [_HWND, ctypes.c_int]
user32.ShowWindow.restype = ctypes.c_bool
user32.GetWindowRect.argtypes = [_HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = ctypes.c_bool
user32.SetWindowPos.argtypes = [_HWND, _HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
user32.SetWindowPos.restype = ctypes.c_bool
user32.GetWindowThreadProcessId.argtypes = [_HWND, ctypes.POINTER(_DWORD)]
user32.GetWindowThreadProcessId.restype = _DWORD
user32.AttachThreadInput.argtypes = [_DWORD, _DWORD, ctypes.c_bool]
user32.AttachThreadInput.restype = ctypes.c_bool
kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = _DWORD

CREATE_NO_WINDOW = 0x08000000


def _popen(cmd):
    return subprocess.run(
        cmd,
        capture_output=True,
        timeout=30,
        creationflags=CREATE_NO_WINDOW,
    )


# ---------------------------------------------------------------- 进程
def process_exists(name: str) -> bool:
    """按映像名（如 MAA.exe）判断进程是否存在。"""
    r = _popen(["tasklist", "/FI", f"IMAGENAME eq {name}", "/NH", "/FO", "CSV"])
    out = r.stdout.decode("gbk", "ignore")
    return name.lower() in out.lower()


def kill_process(name: str) -> bool:
    """taskkill /F /IM，返回是否成功（进程本就不在也算 True）。"""
    r = _popen(["taskkill", "/F", "/IM", name])
    out = (r.stdout + r.stderr).decode("gbk", "ignore")
    return r.returncode == 0 or "not found" in out.lower() or "没有找到" in out


def kill_pid(pid: int) -> None:
    _popen(["taskkill", "/F", "/T", "/PID", str(pid)])


def pids_of(name: str):
    """返回映像名对应的所有 PID。"""
    r = _popen(["tasklist", "/FI", f"IMAGENAME eq {name}", "/FO", "CSV", "/NH"])
    out = r.stdout.decode("gbk", "ignore")
    pids = []
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) >= 2 and parts[0].lower() == name.lower() and parts[1].isdigit():
            pids.append(int(parts[1]))
    return pids


def window_of_process(name: str, visible_only=True, min_area=0):
    """按进程映像名找主窗口（面积最大）。"""
    best = None
    for pid in pids_of(name):
        w = window_by_pid(pid, visible_only=visible_only, min_area=min_area)
        if w and (best is None or w.area > best.area):
            best = w
    return best


def kill_adb() -> None:
    for name in ("adb.exe", "ADB.exe"):
        if process_exists(name):
            kill_process(name)


# ---------------------------------------------------------------- 窗口
class WinInfo:
    __slots__ = ("hwnd", "title", "cls", "pid", "visible", "rect")

    def __init__(self, hwnd, title, cls, pid, visible, rect):
        self.hwnd = hwnd
        self.title = title
        self.cls = cls
        self.pid = pid
        self.visible = visible
        self.rect = rect  # (left, top, right, bottom)

    @property
    def width(self):
        return self.rect[2] - self.rect[0]

    @property
    def height(self):
        return self.rect[3] - self.rect[1]

    @property
    def area(self):
        return max(0, self.width) * max(0, self.height)

    def __repr__(self):
        return f"<Win {self.title!r} cls={self.cls!r} pid={self.pid} vis={self.visible} rect={self.rect}>"


def _text(hwnd, fn):
    # 不能用 fn(hwnd, None, 0) 取长度：GetWindowTextW(h, NULL, 0) 返回 0（之前就是这里导致标题永远为空）
    buf = ctypes.create_unicode_buffer(512)
    fn(hwnd, buf, 512)
    return buf.value


def get_rect(hwnd):
    r = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return (0, 0, 0, 0)
    return (r.left, r.top, r.right, r.bottom)


def class_name(hwnd):
    return _text(hwnd, user32.GetClassNameW)


def title_of(hwnd):
    return _text(hwnd, user32.GetWindowTextW)


def get_pid(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def enum_windows():
    """所有可见或隐藏的顶层窗口。"""
    result = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, lparam):
        try:
            title = title_of(hwnd)
            result.append(
                WinInfo(
                    hwnd=hwnd,
                    title=title,
                    cls=class_name(hwnd),
                    pid=get_pid(hwnd),
                    visible=bool(user32.IsWindowVisible(hwnd)),
                    rect=get_rect(hwnd),
                )
            )
        except Exception:
            pass
        return True

    user32.EnumWindows(cb, 0)
    return result


def window_by_pid(pid, visible_only=True, largest=True, min_area=0):
    """找某进程的主窗口（默认取面积最大的可见窗口）。

    min_area：过滤掉 22x22 这类托盘/辅助小窗（MaaEnd 启动瞬间先冒出来的就是它）。
    """
    wins = [
        w
        for w in enum_windows()
        if w.pid == pid and (w.visible or not visible_only) and w.area >= max(min_area, 1)
    ]
    if not wins:
        return None
    return max(wins, key=lambda w: w.area) if largest else wins[0]


def find_windows(title_prefix=None, cls=None, pid=None, visible_only=True, min_area=0):
    out = []
    for w in enum_windows():
        if visible_only and not w.visible:
            continue
        if title_prefix is not None and not w.title.startswith(title_prefix):
            continue
        if cls is not None and w.cls != cls:
            continue
        if pid is not None and w.pid != pid:
            continue
        if w.area < min_area:
            continue
        out.append(w)
    return out


def hwnd_set():
    return {w.hwnd for w in enum_windows()}


def wait_new_window(before, timeout=30.0, min_area=50_000, visible_only=True):
    """等待出现一个启动前没有的（大）窗口。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        cands = [
            w
            for w in enum_windows()
            if w.hwnd not in before
            and w.area >= min_area
            and (w.visible or not visible_only)
        ]
        if cands:
            return max(cands, key=lambda w: w.area)
        time.sleep(0.4)
    return None


# ---------------------------------------------------------------- 激活 / 点击
def restore(hwnd):
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        time.sleep(0.5)


def activate(hwnd, tries=6):
    """恢复并把窗口带到前台（AttachThreadInput + BringWindowToTop，绕前台锁）。"""
    kernel32 = ctypes.windll.kernel32
    for i in range(tries):
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            time.sleep(0.35)
        if user32.IsWindowVisible(hwnd) and user32.GetForegroundWindow() == hwnd:
            return True
        fg = user32.GetForegroundWindow()
        cur_tid = kernel32.GetCurrentThreadId()
        fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
        tgt_tid = user32.GetWindowThreadProcessId(hwnd, None)
        attached = []
        for tid in (fg_tid, tgt_tid):
            if tid and tid != cur_tid and tid not in attached:
                if user32.AttachThreadInput(cur_tid, tid, True):
                    attached.append(tid)
        try:
            user32.ShowWindow(hwnd, 5)  # SW_SHOW
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
            user32.SetFocus(hwnd)
        finally:
            for tid in attached:
                user32.AttachThreadInput(cur_tid, tid, False)
        time.sleep(0.3)
        if user32.GetForegroundWindow() == hwnd:
            return True
        # 仍不生效：置顶一下再取消置顶（强制提到 Z 序最上层）
        if i >= 1:
            user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # TOPMOST, NOMOVE|NOSIZE|NOACTIVATE
            time.sleep(0.15)
            user32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # NOTOPMOST
            user32.SetForegroundWindow(hwnd)
            time.sleep(0.25)
            if user32.GetForegroundWindow() == hwnd:
                return True
        # 兜底：点一下标题栏
        r = get_rect(hwnd)
        cx = r[0] + max(60, (r[2] - r[0]) // 2)
        cy = r[1] + 14
        click(cx, cy)
        time.sleep(0.3)
        if user32.GetForegroundWindow() == hwnd:
            return True
    return False


def wait_window_ready(hwnd, timeout=90.0, min_area=20_000, stable=1.5, cancel=None):
    """等窗口真正可见、尺寸稳定（Tauri/WebView 启动会先僵住一会儿才画出来）。

    cancel：可选回调（如 ctx.check_stop），每轮调用，用于及时响应停止。
    """
    deadline = time.time() + timeout
    last = None
    since = 0.0
    while time.time() < deadline:
        if cancel is not None:
            cancel()
        w = next((x for x in enum_windows() if x.hwnd == hwnd), None)
        if w is None:
            return None
        if w.visible and w.area >= min_area and not user32.IsIconic(hwnd):
            if w.rect == last:
                if time.time() - since >= stable:
                    return w
            else:
                last = w.rect
                since = time.time()
        time.sleep(0.25)
    return None


def click(x, y):
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.15)
    user32.mouse_event(2, 0, 0, 0, 0)  # LEFTDOWN
    time.sleep(0.06)
    user32.mouse_event(4, 0, 0, 0, 0)  # LEFTUP


def click_rel(hwnd, fx, fy, activate_first=True):
    """按窗口矩形比例点击（fx/fy 为 0~1）。返回落点坐标。"""
    if activate_first:
        activate(hwnd)
    r = get_rect(hwnd)
    x = r[0] + (r[2] - r[0]) * fx
    y = r[1] + (r[3] - r[1]) * fy
    click(x, y)
    return int(x), int(y)


def click_center(hwnd, activate_first=True):
    return click_rel(hwnd, 0.5, 0.5, activate_first=activate_first)

# -*- coding: utf-8 -*-
"""DailyAuto 编排核心。

按 flow.json 顺序执行 modules/<id>，把每一步的日志与状态以事件流输出。

用法：
    python orchestrator.py                  # 跑默认 flow（人类可读日志）
    python orchestrator.py --flow daily     # 指定 flow
    python orchestrator.py --events         # 事件模式：stdout 只输出 JSON 行事件，其余输出全部转到 stderr
    python orchestrator.py --list           # 列出所有步骤与状态

事件（--events）：
    {"event":"run_start","flow":"daily","name":"全套日常","steps":["mumu_start",...],"time":"..."}
    {"event":"step_start","id":"...","name":"...","time":"..."}
    {"event":"log","id":"...","level":"info|ok|warn|err","msg":"...","time":"..."}
    {"event":"step_end","id":"...","status":"done|skipped|failed|stopped","summary":"...","seconds":12.3}
    {"event":"run_end","status":"ok|failed|stopped","seconds":123.4}

停止：向 stdin 写一行 `stop`（GUI 用），或 Ctrl+C（headless）。
"""
import argparse
import importlib.util
import json
import os
import sys
import threading
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common_config import ensure_config_file, load_common, required_missing, resolve as resolve_shared
from fgo_kit import StopRequested

# numpy 自带的 OpenBLAS 在某些 pythonw 启动链下会在 DLL 初始化里卡死；限制单线程可避开线程池初始化。
# 必须在 numpy 被导入前设置，所以放在所有模块导入之前。
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Ctx:
    """传给每个模块 run(ctx) 的上下文。"""

    def __init__(self, orchestrator, step_id, module_dir, params, stop_event):
        self._o = orchestrator
        self.id = step_id
        self.dir = module_dir          # 模块目录
        self.root = ROOT               # 项目根目录
        self.params = params           # 合并后的参数（dict）
        self._stop = stop_event

    # ---- 日志
    def log(self, msg, level="info"):
        self._o.emit({"event": "log", "id": self.id, "level": level, "msg": str(msg), "time": _now()})

    def ok(self, msg):
        self.log(msg, "ok")

    def warn(self, msg):
        self.log(msg, "warn")

    def err(self, msg):
        self.log(msg, "err")

    # ---- 停止控制
    def stopped(self):
        return self._stop.is_set()

    def check_stop(self):
        if self._stop.is_set():
            raise StopRequested()

    def sleep(self, seconds):
        """可被停止打断的等待。"""
        end = time.time() + seconds
        while time.time() < end:
            if self._stop.is_set():
                raise StopRequested()
            time.sleep(min(0.25, max(0.0, end - time.time())))

    def wait_until(self, cond, timeout, interval=0.5, desc=""):
        """轮询 cond() 直到为真；超时抛 TimeoutError（若条件函数一直抛异常，把最后一次原因带在错误里）。"""
        deadline = time.time() + timeout
        last_err = None
        while True:
            self.check_stop()
            try:
                if cond():
                    return True
            except Exception as e:
                last_err = e
            if time.time() >= deadline:
                reason = f"：{desc}" if desc else ""
                if last_err is not None:
                    reason += f"（条件函数最近异常：{type(last_err).__name__}: {last_err}）"
                raise TimeoutError(f"等待超时（{timeout}s）{reason}")
            self.sleep(interval)


class Orchestrator:
    def __init__(self, events=False):
        self.events = events
        self.stop_event = threading.Event()

        ensure_config_file(ROOT / "config.json")
        self.config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        self.flow_doc = json.loads((ROOT / "flow.json").read_text(encoding="utf-8"))

        # 每次运行都另存一份可读日志到 logs/YYYY-MM-DD.log，方便事后排查（GUI 启动看不到 stdout）
        try:
            log_dir = ROOT / "logs"
            log_dir.mkdir(exist_ok=True)
            self.log_path = log_dir / (time.strftime("%Y-%m-%d") + ".log")
        except Exception:
            self.log_path = None

        # 事件模式：把 fd 1 指向 stderr，原始 stdout 留给 JSON 事件
        if events:
            self._event_fd = os.dup(1)
            os.dup2(2, 1)
            self._event_out = os.fdopen(self._event_fd, "w", encoding="utf-8", buffering=1)
            try:
                sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
        else:
            self._event_out = None

    # ---------------------------------------------------------------- 事件输出
    def _file_log(self, ev):
        if not self.log_path:
            return
        try:
            t = ev.get("time", _now()).split(" ")[-1]
            kind = ev.get("event")
            if kind == "log":
                lv = {"ok": "OK", "warn": "!!", "err": "ERR", "info": "--"}.get(ev.get("level"), "--")
                line = f"[{t}] [{lv}] [{ev.get('id')}] {ev.get('msg')}"
            elif kind == "step_start":
                line = f"[{t}] ==== 开始 {ev.get('name')} ({ev.get('id')}) ===="
            elif kind == "step_end":
                line = f"[{t}] ==== {ev.get('status')} {ev.get('id')}  {ev.get('summary','')}  ({ev.get('seconds',0)}s) ===="
            elif kind == "run_start":
                line = f"[{t}] ======== 流程开始 {ev.get('name')} ({ev.get('flow')}) ========"
            elif kind == "run_end":
                line = f"[{t}] ======== 流程结束 {ev.get('status')}  ({ev.get('seconds',0)}s) ========"
            else:
                line = json.dumps(ev, ensure_ascii=False)
            with open(self.log_path, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except Exception:
            pass

    def emit(self, ev):
        self._file_log(ev)
        if self._event_out is not None:
            try:
                self._event_out.write(json.dumps(ev, ensure_ascii=False) + "\n")
                self._event_out.flush()
            except Exception:
                pass
            return
        # 人类可读
        t = ev.get("time", _now()).split(" ")[-1]
        kind = ev["event"]
        if kind == "log":
            print(f"[{t}] [{ev['id']}] {ev['msg']}", flush=True)
        elif kind == "step_start":
            print(f"[{t}] ==== 开始: {ev['name']} ({ev['id']}) ====", flush=True)
        elif kind == "step_end":
            st = ev["status"]
            word = {"done": "完成", "skipped": "跳过", "failed": "失败", "stopped": "已停止"}.get(st, st)
            print(f"[{t}] ==== {word}: {ev['id']}  {ev.get('summary','')}  ({ev.get('seconds',0):.1f}s) ====", flush=True)
        elif kind == "run_start":
            print(f"[{t}] 流程开始: {ev['name']} ({ev['flow']})", flush=True)
        elif kind == "run_end":
            print(f"[{t}] 流程结束: {ev['status']}  ({ev.get('seconds',0):.1f}s)", flush=True)

    # ---------------------------------------------------------------- 模块
    def load_module(self, step_id):
        mdir = ROOT / "modules" / step_id
        mj = mdir / "module.json"
        py = mdir / "run.py"
        if not mj.exists() or not py.exists():
            raise FileNotFoundError(f"模块不存在或缺少 module.json/run.py: {mdir}")
        meta = json.loads(mj.read_text(encoding="utf-8"))
        spec = importlib.util.spec_from_file_location(f"dailyauto_mod_{step_id}", py)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return meta, mod, mdir

    def merged_params(self, step_id, meta):
        """字段默认值 → shared 字段取 config.json 的 common 段 → 步骤自己的配置覆盖。"""
        p = {}
        common = load_common(self.config)
        for f in meta.get("fields", []):
            sv = resolve_shared(common, f)
            p[f["key"]] = sv if sv is not None else f.get("default")
        p.update(self.config.get(step_id, {}))
        return p

    # ---------------------------------------------------------------- 运行
    def run(self, flow_id):
        flows = self.flow_doc.get("flows", {})
        if flow_id not in flows:
            raise SystemExit(f"找不到 flow: {flow_id}（可用: {', '.join(flows)}）")
        flow = flows[flow_id]
        steps = flow.get("steps", [])
        enabled = [s["id"] for s in steps if s.get("enabled", True)]

        t0 = time.time()
        self.emit({"event": "run_start", "flow": flow_id, "name": flow.get("name", flow_id),
                   "steps": enabled, "time": _now()})

        # 开跑前检查：启用的步骤里必填设置（common 里的路径/包名）有没有空着；有空就直接报出来，不白跑前面的步骤
        common = load_common(self.config)
        pre_missing = []
        for sid in enabled:
            mj = ROOT / "modules" / sid / "module.json"
            try:
                meta = json.loads(mj.read_text(encoding="utf-8"))
            except Exception:
                continue  # 模块缺失 / 读不了留给下面的正式循环上报
            miss = required_missing(common, meta.get("fields", []))
            if miss:
                pre_missing.append((sid, meta.get("name", sid), miss))
        if pre_missing:
            for sid, name, miss in pre_missing:
                labels = "、".join(lbl for _k, lbl in miss)
                self.emit({"event": "step_start", "id": sid, "name": name, "time": _now()})
                self.emit({"event": "log", "id": sid, "level": "err",
                           "msg": f"设置未填写：{labels}（打开界面右上角「⚙ 设置」补全后再运行）", "time": _now()})
                self.emit({"event": "step_end", "id": sid, "status": "failed",
                           "summary": f"设置未填写：{labels}", "seconds": 0.0, "time": _now()})
            self.emit({"event": "run_end", "status": "failed", "seconds": round(time.time() - t0, 1), "time": _now()})
            return "failed"

        for s in steps:
            if not s.get("enabled", True):
                self.emit({"event": "step_end", "id": s["id"], "status": "skipped",
                           "summary": "未启用", "seconds": 0.0, "time": _now()})

        overall = "ok"
        # FGO 启动 / 搓苹果偶发被弹窗、公告等一次性干扰打断时，自动把这两步重跑一遍
        # （每一步各自最多重试 1 次；重跑时从「启动到主界面」开始，因为搓苹果失败会把 FGO 关掉）
        retry_pair = ("fgo_start", "fgo_apple")
        retry_names = {"fgo_start": "启动到主界面", "fgo_apple": "搓苹果"}
        retried = set()
        queue = list(enabled)
        i = 0
        while i < len(queue):
            sid = queue[i]
            i += 1
            if self.stop_event.is_set():
                overall = "stopped"
                break
            try:
                meta, mod, mdir = self.load_module(sid)
            except Exception as e:
                self.emit({"event": "step_start", "id": sid, "name": sid, "time": _now()})
                self.emit({"event": "log", "id": sid, "level": "err", "msg": f"加载模块失败: {e}", "time": _now()})
                self.emit({"event": "step_end", "id": sid, "status": "failed",
                           "summary": f"加载模块失败: {e}", "seconds": 0.0, "time": _now()})
                overall = "failed"
                if self.flow_doc.get("stop_on_fail", True):
                    break
                continue

            name = meta.get("name", sid)
            params = self.merged_params(sid, meta)
            ctx = Ctx(self, sid, mdir, params, self.stop_event)
            self.emit({"event": "step_start", "id": sid, "name": name, "time": _now()})
            st = time.time()
            status, summary = "done", ""
            try:
                res = mod.run(ctx)
                if isinstance(res, tuple):
                    status, summary = res
                elif isinstance(res, str):
                    status = res
            except StopRequested:
                status, summary = "stopped", "用户停止"
            except TimeoutError as e:
                status, summary = "failed", str(e)
                ctx.err(f"失败: {e}")
            except Exception as e:
                status, summary = "failed", f"{type(e).__name__}: {e}"
                ctx.err(f"异常: {e}")
                for ln in traceback.format_exc().splitlines()[-6:]:
                    ctx.log(ln, "err")
            dt = time.time() - st
            self.emit({"event": "step_end", "id": sid, "status": status, "summary": summary,
                       "seconds": round(dt, 1), "time": _now()})

            if status == "failed":
                if sid in retry_pair and sid not in retried:
                    retried.add(sid)
                    redo = [s for s in retry_pair if s in enabled and
                            (retry_pair.index(s) <= retry_pair.index(sid))]
                    self.emit({"event": "log", "id": sid, "level": "warn", "time": _now(),
                               "msg": "失败，自动重新执行一遍：" + " → ".join(retry_names.get(s, s) for s in redo)})
                    queue[i:i] = redo
                    continue
                overall = "failed"
                if self.flow_doc.get("stop_on_fail", True):
                    break
            elif status == "stopped" or self.stop_event.is_set():
                overall = "stopped"
                break

        self.emit({"event": "run_end", "status": overall, "seconds": round(time.time() - t0, 1), "time": _now()})
        return overall


def _stdin_watcher(stop_event):
    """监听 stdin 的 stop 指令。

    踩坑记录：
    1. 不能用 `for line in sys.stdin`（管道下带预读缓冲，单行 stop 可能一直不返回）。
    2. 也不能用阻塞的 `os.read(0, ...)`：Windows 上后台线程阻塞在管道读期间，
       主线程加载 numpy/OpenBLAS 的 DLL 会死锁卡死（从计划任务启动的 GUI 拉起编排器时必现）。
    所以改为轮询：管道用 PeekNamedPipe 看有没有数据再读，控制台用 kbhit 看按键。
    """
    if os.name != "nt":
        return  # 仅支持 Windows（下面依赖 msvcrt / kernel32；放在 import 之前避免非 Windows 分支永远不可达）
    try:
        import ctypes
        import msvcrt

        buf = b""

        def _feed(data):
            nonlocal buf
            buf += data
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if line.strip().lower() in (b"stop", b"quit", b"q"):
                    stop_event.set()
                    return True
            # 也允许不带换行的单个指令（控制台逐字符输入时）
            if buf.strip().lower() in (b"stop", b"quit", b"q"):
                stop_event.set()
                return True
            return False

        try:
            handle = msvcrt.get_osfhandle(0)
        except Exception:
            return  # 没有 stdin
        k32 = ctypes.windll.kernel32
        k32.GetFileType.argtypes = [ctypes.c_void_p]
        k32.GetFileType.restype = ctypes.c_uint32
        ftype = k32.GetFileType(ctypes.c_void_p(handle))
        if ftype == 3:  # FILE_TYPE_PIPE
            k32.PeekNamedPipe.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32,
                                          ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p]
            k32.PeekNamedPipe.restype = ctypes.c_int
            avail = ctypes.c_uint32(0)
            while True:
                avail.value = 0
                ok = k32.PeekNamedPipe(ctypes.c_void_p(handle), None, 0, None, ctypes.byref(avail), None)
                if ok and avail.value > 0:
                    data = os.read(0, avail.value)
                    if not data:
                        return
                    if _feed(data):
                        return
                else:
                    time.sleep(0.15)
        elif ftype == 2:  # FILE_TYPE_CHAR：控制台
            while True:
                if msvcrt.kbhit():
                    ch = msvcrt.getwch()
                    if _feed(ch.encode("ascii", "ignore")):
                        return
                time.sleep(0.15)
        # 其他类型（NUL / 文件等）读不到 stop 指令，直接结束监听线程
    except Exception:
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--flow", default=None)
    ap.add_argument("--events", action="store_true")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()

    orch = Orchestrator(events=args.events)

    if args.list:
        flows = orch.flow_doc.get("flows", {})
        for fid, f in flows.items():
            print(f"flow {fid}: {f.get('name')}")
            for s in f.get("steps", []):
                print(f"  - {s['id']}  enabled={s.get('enabled', True)}")
        return 0

    flow_id = args.flow or orch.flow_doc.get("default") or "daily"

    threading.Thread(target=_stdin_watcher, args=(orch.stop_event,), daemon=True).start()

    try:
        overall = orch.run(flow_id)
    except KeyboardInterrupt:
        orch.stop_event.set()
        overall = "stopped"
    return 0 if overall == "ok" else (2 if overall == "stopped" else 1)


if __name__ == "__main__":
    sys.exit(main())

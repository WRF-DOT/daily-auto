# -*- coding: utf-8 -*-
"""FGO 模块公共运行时（fgo_start / fgo_apple / fgo_stage 共用）。

- 资源：统一放在 fgo_common/resource（一个 bundle 加载全部 pipeline JSON + 模板图）
- 包名：自动扫描所有 StartApp / StopApp 节点，用 config 里的 package 覆盖（渠道服 / 官服一处切换）
- 调试缓存：每次运行前清掉 runtime/debug 下上一轮的 vision/on_error 截图和 maafw.log
- 执行：FgoSession.connect() → run(entry) → 返回实际经过的节点名
"""
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COMMON_RES = ROOT / "fgo_common" / "resource"
STAGES_FILE = ROOT / "fgo_common" / "stages.json"


class StopRequested(Exception):
    """流程被用户/上层要求停止（编排器 ctx.check_stop / sleep 抛出，模块与 fgo_kit 共用同一类）。"""


# ---------------------------------------------------------------- 关卡注册表
def load_stages():
    """读取 fgo_common/stages.json 里的 stages 列表。"""
    try:
        doc = json.loads(STAGES_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []
    return [s for s in doc.get("stages", []) if isinstance(s, dict)]


# 关卡注册表里引用 pipeline 节点的字段（改了 pipeline 节点名要同步改 stages.json）
STAGE_NODE_KEYS = ("entry", "confirm_node", "goal_node")


def missing_stage_nodes(stage):
    """检查关卡记录引用的节点 / overrides 节点 / 模板图是否都存在。

    返回 ["entry=xxx", "overrides=xxx", "模板=xxx", ...]；空列表表示引用完整。
    防止改 pipeline 节点名或删模板图后 stages.json 静默失效。
    """
    nodes = pipeline_nodes()
    img_dir = COMMON_RES / "image"
    miss = [f"{k}={stage.get(k)}" for k in STAGE_NODE_KEYS if stage.get(k) not in nodes]
    for node_name, ov in (stage.get("overrides") or {}).items():
        if node_name not in nodes:
            miss.append(f"overrides={node_name}")
        tpl = (ov or {}).get("template")
        for t in ([tpl] if isinstance(tpl, str) else (tpl or [])):
            if isinstance(t, str) and not (img_dir / t).is_file():
                miss.append(f"模板={t}")
    return miss


def stage_by_name(name):
    for s in load_stages():
        if s.get("name") == name:
            return s
    names = "、".join(x.get("name", "?") for x in load_stages()) or "（空）"
    raise ValueError(f"未知关卡：{name}（可选：{names}）")


# ---------------------------------------------------------------- pipeline 工具
def pipeline_nodes():
    """汇总 fgo_common/resource/pipeline/*.json 的所有节点定义。"""
    nodes = {}
    for f in sorted((COMMON_RES / "pipeline").glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        for k, v in data.items():
            if isinstance(v, dict) and not k.startswith("$"):
                nodes[k] = v
    return nodes


def package_overrides(pkg):
    """所有 StartApp / StopApp 节点统一改成 pkg（官服只需改 config 的 package）。"""
    return {
        name: {"package": pkg}
        for name, node in pipeline_nodes().items()
        if node.get("action") in ("StartApp", "StopApp")
    }


def clean_debug(runtime):
    """清掉上一轮 maafw 留下的调试缓存。

    save_draw=True 时每次识别都会往 debug/vision 存图，失败时 debug/on_error 再存全屏图，
    单次运行能攒下几百 MB（实测一天 7200+ 张 / 540MB）。每次开跑前清掉，只保留最近一轮现场。
    """
    debug = Path(runtime) / "debug"
    removed = 0
    for sub in ("vision", "on_error"):
        d = debug / sub
        if not d.is_dir():
            continue
        for f in d.iterdir():
            try:
                if f.is_file():
                    f.unlink()
                    removed += 1
            except OSError:
                pass
    log = debug / "maafw.log"
    try:
        if log.is_file():
            log.unlink()
    except OSError:
        pass
    return removed


class FgoSession:
    """一次 FGO 自动化会话：连 maafw → 跑一个入口节点 → 可关闭游戏、清理调试缓存。"""

    def __init__(self, ctx):
        self.ctx = ctx
        self.p = ctx.params
        self.runtime = ctx.dir / "runtime"
        self.ctrl = None
        self.tasker = None
        self.pkg = ""

    @property
    def debug_log(self):
        return self.runtime / "debug" / "maafw.log"

    def connect(self):
        """初始化 maafw、加载资源、连接 MuMu 的 ADB。返回 (ok, 错误文案)。"""
        ctx = self.ctx
        t0 = time.time()
        ctx.log("导入 maafw 绑定 …")
        from maa.controller import AdbController
        from maa.resource import Resource
        from maa.tasker import Tasker
        from maa.toolkit import Toolkit
        from maa.define import MaaAdbInputMethodEnum, MaaAdbScreencapMethodEnum

        self.runtime.mkdir(exist_ok=True)
        removed = clean_debug(self.runtime)
        if removed:
            ctx.log(f"已清理上一轮调试截图缓存: {removed} 个文件（debug/vision、debug/on_error）")
        ctx.log(f"maafw 导入完成（{time.time() - t0:.2f}s），初始化运行时 …")

        Toolkit.init_option(
            self.runtime,
            {
                "logging": True,
                "recording": False,
                "save_draw": True,
                "show_hit_draw": False,
                "stdout_level": 3,
            },
        )
        Tasker.set_save_on_error(True)

        res = Resource()
        ctx.log("加载资源 bundle ...")
        if not res.post_bundle(str(COMMON_RES)).wait().succeeded:
            return False, "资源加载失败（检查 pipeline JSON / image 模板）"

        pkg = str(self.p.get("package", "")).strip() or "com.bilibili.fgo.vivo"
        self.pkg = pkg
        try:
            ok_ov = res.override_pipeline(package_overrides(pkg))
            if not ok_ov:
                ctx.warn("覆盖包名失败，继续使用 pipeline 默认包名")
        except Exception as e:
            ctx.warn(f"覆盖包名异常（继续用 pipeline 默认）: {e}")
        ctx.log(f"游戏包名: {pkg}")

        ctrl = AdbController(
            adb_path=self.p["adb_path"],
            address=self.p["address"],
            screencap_methods=MaaAdbScreencapMethodEnum.Default,
            input_methods=MaaAdbInputMethodEnum.Default,
        )
        ctrl.set_screenshot_target_long_side(1280)
        # 新起的 adb server 可能还没登记该地址（只识别 emulator-5556），先 connect 一次
        try:
            import subprocess

            r = subprocess.run(
                [self.p["adb_path"], "connect", self.p["address"]],
                capture_output=True,
                timeout=10,
                creationflags=0x08000000,
            )
            ctx.log("adb connect: " + (r.stdout + r.stderr).decode("utf-8", "ignore").strip()[:80])
        except Exception as e:
            ctx.warn(f"adb connect 失败（不致命）: {e}")

        ctx.log(f"连接 ADB {self.p['address']} ...")
        # 连上且能截到图（分辨率非 0）才算真的可用；刚开机时 adb shell 可能还没通
        connected = False
        deadline = time.time() + 90
        while time.time() < deadline:
            ctx.check_stop()
            okc = ctrl.post_connection().wait().succeeded
            # ctrl.resolution 在第一次截图前一直是 (0,0)，必须真截一张图判断设备可用
            shot_ok = okc and ctrl.post_screencap().wait().succeeded
            if shot_ok:
                connected = True
                break
            ctx.log("ADB 已连但截图失败（设备可能还没完全起来），2s 后重试 …", "warn")
            ctx.sleep(2.0)
        if not connected:
            return False, "ADB 连接失败或设备未就绪（确认 MuMu 实例已启动且 adb shell 可用）"
        ctx.log(f"已连接且截图成功，设备分辨率 = {ctrl.resolution}")

        tasker = Tasker()
        if not tasker.bind(res, ctrl):
            return False, "Tasker 绑定资源/控制器失败"
        self.ctrl = ctrl
        self.tasker = tasker
        return True, ""

    def run(self, entry, pipeline_override=None):
        """执行 pipeline 入口节点，返回 (job_succeeded, names, elapsed)。

        用户要求停止时：中断 task、强制关闭游戏，然后抛出 StopRequested 让编排器收尾。
        """
        ctx = self.ctx
        ctx.log(f"开始执行入口节点: {entry}")
        t0 = time.time()
        job = self.tasker.post_task(entry, pipeline_override or None)
        try:
            while not job.done:
                ctx.check_stop()
                time.sleep(0.3)
        except StopRequested:
            ctx.warn("收到停止请求，正在中断 FGO 任务并关闭游戏 …")
            self._abort_task()
            raise
        except BaseException:
            self._abort_task()
            raise
        elapsed = time.time() - t0
        detail = job.get()
        names = [n.name for n in detail.nodes] if detail else []
        return bool(job.succeeded), names, elapsed

    def _abort_task(self):
        """中断 maafw task 并强制关闭游戏（停止 / 异常收尾共用）。"""
        try:
            self.tasker.post_stop()
        except Exception:
            pass
        time.sleep(1.0)
        try:
            self.close_app()
        except Exception:
            pass

    def close_app(self):
        """强制关闭游戏（adb am force-stop，走同一个 controller，不另起 adb）。"""
        if self.ctrl is not None and self.pkg:
            self.ctrl.post_stop_app(self.pkg).wait()

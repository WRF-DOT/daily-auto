# -*- coding: utf-8 -*-
"""FGO 每日搓苹果（MaaFramework Pipeline）。

返回状态：
    done    完整成功链（经过节点 完成_关闭FGO）
    skipped 体力不足跳过（经过节点 步骤_检查体力不足）
    failed  其他
"""
import time


def _clean_debug(runtime):
    """清理上一次 FGO 运行留下的调试缓存。

    save_draw=True 时 maafw 每次识别都会往 debug/vision 存一张图，失败时 debug/on_error
    再存一张全屏图，单次运行就能攒下几百 MB（实测一天 7200+ 张 / 540MB）。
    所以每次开跑前把上一轮的清掉，只保留下最近一轮的现场，避免无限增长。
    """
    debug = runtime / "debug"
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


def _do_run(ctx):
    _t = time.time()
    ctx.log("导入 maafw 绑定 …")
    from maa.controller import AdbController
    from maa.resource import Resource
    from maa.tasker import Tasker
    from maa.toolkit import Toolkit
    from maa.define import MaaAdbInputMethodEnum, MaaAdbScreencapMethodEnum

    p = ctx.params
    mod_dir = ctx.dir
    runtime = mod_dir / "runtime"
    runtime.mkdir(exist_ok=True)
    removed = _clean_debug(runtime)
    if removed:
        ctx.log(f"已清理上一轮调试截图缓存: {removed} 个文件（debug/vision、debug/on_error）")
    ctx.log(f"maafw 导入完成（{time.time() - _t:.2f}s），初始化运行时 …")

    Toolkit.init_option(
        runtime,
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
    if not res.post_bundle(str(mod_dir / "resource")).wait().succeeded:
        return ("failed", "资源加载失败（检查 pipeline JSON / image 模板）")

    # pipeline JSON 里的 StartApp/StopApp 包名是按 vivo 渠道服写的；按 config 的 package 覆盖，
    # 这样官服（B服）只需把 package 改成 com.bilibili.fatego，不用改 pipeline 文件。
    pkg = str(p["package"]).strip() or "com.bilibili.fgo.vivo"
    try:
        ok_ov = res.override_pipeline({
            n: {"package": pkg}
            for n in ("FGO_搓苹果", "步骤_检查体力不足", "完成_关闭FGO", "失败_关闭FGO")
        })
        if not ok_ov:
            ctx.warn("覆盖包名失败，继续使用 pipeline 默认包名")
    except Exception as e:
        ctx.warn(f"覆盖包名异常（继续用 pipeline 默认）: {e}")
    ctx.log(f"游戏包名: {pkg}")

    ctrl = AdbController(
        adb_path=p["adb_path"],
        address=p["address"],
        screencap_methods=MaaAdbScreencapMethodEnum.Default,
        input_methods=MaaAdbInputMethodEnum.Default,
    )
    ctrl.set_screenshot_target_long_side(1280)
    # 新起的 adb server 可能还没登记该地址（只识别 emulator-5556），先 connect 一次
    try:
        import subprocess
        r = subprocess.run([p["adb_path"], "connect", p["address"]], capture_output=True, timeout=10,
                           creationflags=0x08000000)
        ctx.log("adb connect: " + (r.stdout + r.stderr).decode("utf-8", "ignore").strip()[:80])
    except Exception as e:
        ctx.warn(f"adb connect 失败（不致命）: {e}")
    ctx.log(f"连接 ADB {p['address']} ...")
    # 连上且能截到图（分辨率非 0）才算真的可用；刚开机时 adb shell 可能还没通
    connected = False
    deadline = time.time() + 90
    while time.time() < deadline:
        ctx.check_stop()
        okc = ctrl.post_connection().wait().succeeded
        # 注意：ctrl.resolution 在第一次截图之前一直是 (0,0)，必须用真截一张图来判断设备可用
        shot_ok = okc and ctrl.post_screencap().wait().succeeded
        if shot_ok:
            connected = True
            break
        ctx.log(f"ADB 已连但截图失败（设备可能还没完全起来），2s 后重试 …", "warn")
        ctx.sleep(2.0)
    if not connected:
        return ("failed", "ADB 连接失败或设备未就绪（确认 MuMu 实例已启动且 adb shell 可用）")
    ctx.log(f"已连接且截图成功，设备分辨率 = {ctrl.resolution}")

    tasker = Tasker()
    if not tasker.bind(res, ctrl):
        return ("failed", "Tasker 绑定资源/控制器失败")

    entry = p["entry"]
    ctx.log(f"开始执行入口节点: {entry}")
    t0 = time.time()
    job = tasker.post_task(entry)
    try:
        while not job.done:
            ctx.check_stop()
            time.sleep(0.3)
    except BaseException as e:
        if type(e).__name__ == "StopRequested":
            ctx.warn("收到停止请求，正在中断 FGO 任务并关闭游戏 …")
            try:
                tasker.post_stop()
            except Exception:
                pass
            time.sleep(1.0)
            try:
                ctrl.post_stop_app(p["package"]).wait()
            except Exception:
                pass
        raise
    elapsed = time.time() - t0
    detail = job.get()
    names = [n.name for n in detail.nodes] if detail else []
    hit_done = "完成_关闭FGO" in names
    hit_skip = "步骤_检查体力不足" in names
    hit_fail = "失败_关闭FGO" in names
    ok = bool(job.succeeded and hit_done and not hit_fail)

    if ok:
        ctx.ok(f"完整成功链，耗时 {elapsed:.1f}s")
        if names:
            ctx.log("经过节点: " + " -> ".join(names))
        return ("done", f"搓苹果成功（{elapsed:.1f}s）")
    if job.succeeded and hit_skip and not hit_fail:
        ctx.log("经过节点: " + " -> ".join(names))
        if p["skip_low_ap"] == "直接判失败":
            return ("failed", "体力不足（已设置为直接判失败）")
        return ("skipped", "体力不足（AP<40），跳过兑换")

    ctx.err(f"任务失败，耗时 {elapsed:.1f}s")
    if names:
        ctx.log("经过节点: " + " -> ".join(names))
    try:
        ctrl.post_stop_app(p["package"]).wait()
        ctx.log("已强制关闭 FGO 收尾")
    except Exception as e:
        ctx.warn(f"收尾失败: {e}")
    ctx.log(f"调试日志: {runtime / 'debug' / 'maafw.log'}")
    return ("failed", "FGO 搓苹果失败（见日志）")


def run(ctx):
    try:
        return _do_run(ctx)
    except Exception as e:
        # maafw 内部异常不要漏掉调试日志路径
        ctx.err(f"异常: {type(e).__name__}: {e}")
        raise

# -*- coding: utf-8 -*-
"""FGO 每日搓苹果（MaaFramework Pipeline）。

要求进入时游戏已在前台主界面（由「FGO 启动到主界面」负责）；结束时关闭 FGO。

返回状态：
    done    完整成功链（经过节点 完成_关闭FGO）
    skipped 体力不足跳过（经过节点 步骤_检查体力不足）
    failed  其他
"""
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from fgo_kit import FgoSession

DONE = "完成_关闭FGO"
SKIP = "步骤_检查体力不足"
FAIL = "失败_关闭FGO"


def run(ctx):
    p = ctx.params
    s = FgoSession(ctx)
    ok, err = s.connect()
    if not ok:
        return ("failed", err)

    entry = p.get("entry") or "步骤_进入主界面入口"
    job_ok, names, elapsed = s.run(entry)
    hit_done = DONE in names
    hit_skip = SKIP in names
    hit_fail = FAIL in names
    ok = bool(job_ok and hit_done and not hit_fail)

    if ok:
        ctx.ok(f"完整成功链，耗时 {elapsed:.1f}s")
        if names:
            ctx.log("经过节点: " + " -> ".join(names))
        return ("done", f"搓苹果成功（{elapsed:.1f}s）")
    if job_ok and hit_skip and not hit_fail:
        ctx.log("经过节点: " + " -> ".join(names))
        if p.get("skip_low_ap") == "直接判失败":
            return ("failed", "体力不足（已设置为直接判失败）")
        return ("skipped", "体力不足（AP<40），跳过兑换")

    ctx.err(f"任务失败，耗时 {elapsed:.1f}s")
    if names:
        ctx.log("经过节点: " + " -> ".join(names))
    try:
        s.close_app()
        ctx.log("已强制关闭 FGO 收尾")
    except Exception as e:
        ctx.warn(f"收尾失败: {e}")
    ctx.log(f"调试日志: {s.debug_log}")
    return ("failed", "FGO 搓苹果失败（见日志）")

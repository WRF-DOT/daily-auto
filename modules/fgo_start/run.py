# -*- coding: utf-8 -*-
"""FGO 启动到主界面（不关游戏）。

返回状态：
    done    到达主界面（命中节点 到达主界面）
    failed  启动/进入主界面失败（已关闭 FGO）
"""
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from fgo_kit import FgoSession

GOAL = "到达主界面"
FAIL = "失败_关闭FGO"


def run(ctx):
    s = FgoSession(ctx)
    ok, err = s.connect()
    if not ok:
        return ("failed", err)

    entry = ctx.params.get("entry") or "FGO_启动"
    job_ok, names, elapsed = s.run(entry)

    if job_ok and GOAL in names and FAIL not in names:
        ctx.ok(f"已进入 FGO 主界面（{elapsed:.1f}s）")
        if names:
            ctx.log("经过节点: " + " -> ".join(names))
        return ("done", f"FGO 已就绪（{elapsed:.1f}s）")

    ctx.err(f"启动失败，耗时 {elapsed:.1f}s")
    if names:
        ctx.log("经过节点: " + " -> ".join(names))
    try:
        s.close_app()
        ctx.log("已关闭 FGO 收尾")
    except Exception as e:
        ctx.warn(f"收尾失败: {e}")
    ctx.log(f"调试日志: {s.debug_log}")
    return ("failed", "FGO 未进入主界面（见日志）")

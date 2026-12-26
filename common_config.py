# -*- coding: utf-8 -*-
"""共享设置（config.json 的 common 段）：多个步骤共用的路径 / 包名 / 端口只填一次。

module.json 的字段上带 "shared": "<name>" 表示该字段从 common 读取（GUI 步骤面板不再重复显示，
统一在右上角「设置」里改）。orchestrator.merged_params 和 app._params_of 都走这里的 resolve()。
"""

DEFAULTS = {
    "fgo_package": "com.bilibili.fgo.vivo",
    "adb_path": r"D:\Program Files\Netease\MuMuPlayer-12.0\shell\adb.exe",
    "adb_port": 16416,
    "mumu_manager": r"D:\Program Files\Netease\MuMuPlayer-12.0\nx_main\MuMuManager.exe",
    "mumu_index": 1,
}

# 设置对话框里显示的条目：(common 键, 标签, 类型, 说明)
FIELDS = [
    ("fgo_package", "FGO 游戏包名", "text",
     "渠道服 vivo：com.bilibili.fgo.vivo　官服（B服）：com.bilibili.fatego"),
    ("adb_path", "ADB 路径", "text",
     "MuMu 自带的 adb：MuMuPlayer-12.0\\shell\\adb.exe"),
    ("adb_port", "ADB 端口", "number",
     "默认 16416；FGO / 明日方舟连接 127.0.0.1:<端口>"),
    ("mumu_manager", "MuMuManager 路径", "text", "MuMu 管理器：MuMuPlayer-12.0\\nx_main\\MuMuManager.exe"),
    ("mumu_index", "MuMu 实例索引", "number", "默认 1（多开时按 MuMu 里的序号填）"),
]


def load_common(config_doc):
    """从 config.json 的整个 dict 里取 common 段（缺的用默认值补齐）。"""
    common = dict(DEFAULTS)
    raw = (config_doc or {}).get("common") or {}
    for k, v in raw.items():
        if v is not None and v != "":
            common[k] = v
    return common


def resolve(common, field):
    """字段带 shared 时返回 common 里对应的值；不带 shared 返回 None。"""
    key = field.get("shared")
    if not key:
        return None
    if key == "package":
        v = common.get("fgo_package")
    elif key == "adb_path":
        v = common.get("adb_path")
    elif key == "adb_port":
        v = common.get("adb_port")
    elif key == "adb_address":
        v = f"127.0.0.1:{common.get('adb_port')}"
    elif key == "mumu_manager":
        v = common.get("mumu_manager")
    elif key == "mumu_index":
        v = common.get("mumu_index")
    else:
        v = common.get(key)
    if field.get("type") == "number" and v is not None:
        try:
            v = int(float(v))
        except (TypeError, ValueError):
            pass
    return v

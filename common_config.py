# -*- coding: utf-8 -*-
"""公用设置（config.json 的 common 段）：装机配置一次就好的参数统一放这里。

原则：
- 对「玩游戏」没影响、换机器 / 重装才需要改的东西（路径、包名、端口、按钮比例、超时）→ common，在界面「⚙ 设置」页里改。
- 每次可能想换的玩法选择（关卡、结束判定、体力不足时怎么办）→ 留在步骤面板里。

module.json 的字段带 "shared": "<common 键>" 表示该字段从 common 读取（步骤面板不显示，统一在设置页改）；
orchestrator.merged_params 和 app._params_of 都走这里的 resolve()。
"""

DEFAULTS = {
    # MuMu / ADB
    "mumu_manager": r"D:\Program Files\Netease\MuMuPlayer-12.0\nx_main\MuMuManager.exe",
    "mumu_index": 1,
    "adb_path": r"D:\Program Files\Netease\MuMuPlayer-12.0\shell\adb.exe",
    "adb_port": 16416,
    # FGO
    "fgo_package": "com.bilibili.fgo.vivo",
    # BBC
    "bbc_exe": r"D:\ceshi\BBchannel\dist\BBchannel64\BBchannel.exe",
    "bbc_cwd": r"D:\ceshi\BBchannel",
    # MAA / 明日方舟
    "maa_exe": r"C:\Users\wangr\Downloads\MAA-v4.24.0-win-x64\MAA.exe",
    "maa_gui_log": r"C:\Users\wangr\Downloads\MAA-v4.24.0-win-x64\debug\gui.log",
    "ark_package": "com.hypergryph.arknights",
    "maa_link_btn_x": 0.187,
    "maa_link_btn_y": 0.934,
    # 终末地 / MAAEnd
    "endfield_launcher": r"D:\三角\Hypergryph Launcher\Launcher.exe",
    "endfield_btn_x": 0.838,
    "endfield_btn_y": 0.875,
    "endfield_title_wait": 30,
    "endfield_title_click": "是",
    "maaend_exe": r"C:\Users\wangr\Downloads\MaaEnd-win-x86_64-v3.2.0\MaaEnd.exe",
    "maaend_dir": r"C:\Users\wangr\Downloads\MaaEnd-win-x86_64-v3.2.0",
    "maaend_btn_x": 0.601,
    "maaend_btn_y": 0.951,
    # 超时
    "timeout_mumu_start": 90,
    "timeout_mumu_stop": 90,
    "timeout_maa": 2400,
    "timeout_bbc": 10800,
    "timeout_maaend": 7200,
    "timeout_endfield": 240,
    # 收尾
    "cleanup_kill": "MaaEnd.exe,go-service.exe,cpp-algo.exe,Endfield.exe,Games.exe,GamesPerf.exe,PlatformProcess.exe",
}

SELECT_OPTIONS = {
    "endfield_title_click": ["是", "否（手动）"],
}

# 设置页分组：(组标题, [(common 键, 标签, 类型, 说明)])
GROUPS = [
    ("MuMu 模拟器 · ADB", [
        ("mumu_manager", "MuMuManager 路径", "text", r"MuMuPlayer-12.0\nx_main\MuMuManager.exe"),
        ("mumu_index", "MuMu 实例索引", "number", "多开时按 MuMu 里的序号填，默认 1"),
        ("adb_path", "ADB 路径", "text", r"MuMuPlayer-12.0\shell\adb.exe"),
        ("adb_port", "ADB 端口", "number", "默认 16416；连接地址固定 127.0.0.1:<端口>"),
    ]),
    ("FGO", [
        ("fgo_package", "FGO 游戏包名", "text",
         "渠道服 vivo：com.bilibili.fgo.vivo　官服（B服）：com.bilibili.fatego"),
    ]),
    ("FGO 刷关卡 · BBchannel", [
        ("bbc_exe", "BBC 程序路径", "text", r"一般填 ...\BBchannel\dist\BBchannel64\BBchannel.exe 或 启动.cmd"),
        ("bbc_cwd", "BBC 工作目录", "text", r"BBchannel 根目录（读 scripts_settings.json 用）"),
    ]),
    ("明日方舟 · MAA", [
        ("maa_exe", "MAA.exe 路径", "text", ""),
        ("maa_gui_log", "gui.log 路径", "text", r"<MAA 目录>\debug\gui.log"),
        ("ark_package", "方舟包名", "text", "默认 com.hypergryph.arknights"),
        ("maa_link_btn_x", "Link Start 按钮 X 比例", "number", "按钮在窗口里的相对位置（0~1）"),
        ("maa_link_btn_y", "Link Start 按钮 Y 比例", "number", "按钮在窗口里的相对位置（0~1）"),
    ]),
    ("终末地 · 启动器 / MAAEnd", [
        ("endfield_launcher", "终末地启动器路径", "text", r"Hypergryph Launcher\Launcher.exe"),
        ("endfield_btn_x", "开始游戏按钮 X 比例", "number", ""),
        ("endfield_btn_y", "开始游戏按钮 Y 比例", "number", ""),
        ("endfield_title_wait", "标题画面等待(秒)", "number", "游戏窗口出现后等多久再点屏幕中心"),
        ("endfield_title_click", "标题画面自动点击", "select", ""),
        ("maaend_exe", "MaaEnd.exe 路径", "text", ""),
        ("maaend_dir", "MaaEnd 目录", "text", ""),
        ("maaend_btn_x", "开始任务按钮 X 比例", "number", ""),
        ("maaend_btn_y", "开始任务按钮 Y 比例", "number", ""),
    ]),
    ("超时 · 收尾", [
        ("timeout_mumu_start", "启动 MuMu 超时(秒)", "number", ""),
        ("timeout_mumu_stop", "关闭 MuMu 超时(秒)", "number", ""),
        ("timeout_maa", "MAA 超时(秒)", "number", "实测约 18 分钟"),
        ("timeout_bbc", "BBC 超时(秒)", "number", "一天多把、还要等挂助战，默认 3 小时"),
        ("timeout_maaend", "MaaEnd 超时(秒)", "number", "实测约 68 分钟，建议不少于 5400"),
        ("timeout_endfield", "终末地进游戏超时(秒)", "number", ""),
        ("cleanup_kill", "收尾要关闭的进程", "text", "英文逗号分隔的进程名"),
    ]),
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
    if key == "adb_address":
        v = f"127.0.0.1:{common.get('adb_port')}"
    else:
        v = common.get(key)
    if v is None:
        return None
    if field.get("type") == "number":
        try:
            fv = float(v)
            v = fv if isinstance(field.get("default"), float) else int(fv)
        except (TypeError, ValueError):
            pass
    return v

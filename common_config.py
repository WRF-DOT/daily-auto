# -*- coding: utf-8 -*-
"""公用设置（config.json 的 common 段）—— 所有装机参数的唯一声明处。

原则：
- 对「玩游戏」没影响、换机器 / 重装才需要改的东西（路径、包名、端口、按钮比例、超时）→ common，
  在界面「⚙ 设置」页里改。
- 每次可能想换的玩法选择（关卡、结束判定、体力不足时怎么办）→ 留在各步骤的 module.json 与
  config.json 步骤段，在步骤面板里改。

FIELDS 是唯一数据源：设置页按 group 分组渲染、默认值 / 必填校验 / 留空自动推导都以这里为准；
完整的字段表与方法名表见 REFERENCE.md。
"""
import json
import shutil
from pathlib import Path

# 每个字段：
#   key       config.json 的 common 键名（也是 module.json 里 "shared" 填的值）
#   group     设置页分组标题（按首次出现顺序排卡片）
#   label     设置页标签 / 报错提示用的中文名
#   type      "text" | "number" | "select"
#   default   默认值；路径类一律为空（= 未配置，由使用者自己填，不内置作者本机路径）
#   options   type == "select" 时的选项
#   required  True = 启用用到它的步骤前必须填；为空会拦住并提示去设置页
#   derive    留空时从哪个键自动推导（bbc_cwd / maa_gui_log / maaend_dir）
#   hint      设置页标签下方的一行灰色说明
FIELDS = [
    # ---------------- MuMu 模拟器 · ADB
    {"key": "mumu_manager", "group": "MuMu 模拟器 · ADB", "label": "MuMuManager 路径", "type": "text",
     "default": "", "required": True, "hint": r"<MuMu 安装目录>\nx_main\MuMuManager.exe"},
    {"key": "mumu_index", "group": "MuMu 模拟器 · ADB", "label": "MuMu 实例索引", "type": "number",
     "default": 1, "hint": "多开时按 MuMu 里的序号填，默认 1"},
    {"key": "adb_path", "group": "MuMu 模拟器 · ADB", "label": "ADB 路径", "type": "text",
     "default": "", "required": True, "hint": r"<MuMu 安装目录>\shell\adb.exe"},
    {"key": "adb_port", "group": "MuMu 模拟器 · ADB", "label": "ADB 端口", "type": "number",
     "default": 16416, "hint": "默认 16416；连接地址固定 127.0.0.1:<端口>"},
    # ---------------- FGO
    {"key": "fgo_package", "group": "FGO", "label": "FGO 游戏包名", "type": "text",
     "default": "", "required": True,
     "hint": "官服（B服）：com.bilibili.fatego　vivo 渠道服：com.bilibili.fgo.vivo"},
    # ---------------- FGO 刷关卡 · BBchannel
    {"key": "bbc_exe", "group": "FGO 刷关卡 · BBchannel", "label": "BBC 程序路径", "type": "text",
     "default": "", "required": True,
     "hint": r"一般填 <BBchannel>\dist\BBchannel64\BBchannel.exe 或 启动.cmd"},
    {"key": "bbc_cwd", "group": "FGO 刷关卡 · BBchannel", "label": "BBC 工作目录", "type": "text",
     "default": "", "derive": "bbc_exe",
     "hint": r"BBchannel 根目录（读 scripts_settings.json 用）；留空按 BBC 程序路径推导"},
    # ---------------- 明日方舟 · MAA
    {"key": "maa_exe", "group": "明日方舟 · MAA", "label": "MAA.exe 路径", "type": "text",
     "default": "", "required": True, "hint": r"<MAA 目录>\MAA.exe"},
    {"key": "maa_gui_log", "group": "明日方舟 · MAA", "label": "gui.log 路径", "type": "text",
     "default": "", "derive": "maa_exe",
     "hint": r"通常为 <MAA 目录>\debug\gui.log；留空按 MAA.exe 路径推导"},
    {"key": "ark_package", "group": "明日方舟 · MAA", "label": "方舟包名", "type": "text",
     "default": "com.hypergryph.arknights", "hint": "默认 com.hypergryph.arknights"},
    {"key": "maa_link_btn_x", "group": "明日方舟 · MAA", "label": "Link Start 按钮 X 比例", "type": "number",
     "default": 0.187, "hint": "按钮在窗口里的相对位置（0~1）"},
    {"key": "maa_link_btn_y", "group": "明日方舟 · MAA", "label": "Link Start 按钮 Y 比例", "type": "number",
     "default": 0.934, "hint": "按钮在窗口里的相对位置（0~1）"},
    # ---------------- 终末地 · 启动器 / MAAEnd
    {"key": "endfield_launcher", "group": "终末地 · 启动器 / MAAEnd", "label": "终末地启动器路径", "type": "text",
     "default": "", "required": True, "hint": r"<鹰角启动器目录>\Launcher.exe"},
    {"key": "endfield_btn_x", "group": "终末地 · 启动器 / MAAEnd", "label": "开始游戏按钮 X 比例", "type": "number",
     "default": 0.838, "hint": "开始游戏按钮在启动器窗口里的相对位置（0~1）"},
    {"key": "endfield_btn_y", "group": "终末地 · 启动器 / MAAEnd", "label": "开始游戏按钮 Y 比例", "type": "number",
     "default": 0.875, "hint": ""},
    {"key": "endfield_title_wait", "group": "终末地 · 启动器 / MAAEnd", "label": "标题画面等待(秒)", "type": "number",
     "default": 30, "hint": "游戏窗口出现后等多久再点屏幕中心"},
    {"key": "endfield_title_click", "group": "终末地 · 启动器 / MAAEnd", "label": "标题画面自动点击", "type": "select",
     "default": "是", "options": ["是", "否（手动）"], "hint": ""},
    {"key": "maaend_exe", "group": "终末地 · 启动器 / MAAEnd", "label": "MaaEnd.exe 路径", "type": "text",
     "default": "", "required": True, "hint": r"<MaaEnd 目录>\MaaEnd.exe"},
    {"key": "maaend_dir", "group": "终末地 · 启动器 / MAAEnd", "label": "MaaEnd 目录", "type": "text",
     "default": "", "derive": "maaend_exe", "hint": "通常就是 MaaEnd.exe 所在目录；留空按 MaaEnd.exe 路径推导"},
    {"key": "maaend_btn_x", "group": "终末地 · 启动器 / MAAEnd", "label": "开始任务按钮 X 比例", "type": "number",
     "default": 0.601, "hint": "开始任务按钮在 MaaEnd 窗口里的相对位置（0~1）"},
    {"key": "maaend_btn_y", "group": "终末地 · 启动器 / MAAEnd", "label": "开始任务按钮 Y 比例", "type": "number",
     "default": 0.951, "hint": ""},
    # ---------------- 超时 · 收尾
    {"key": "timeout_mumu_start", "group": "超时 · 收尾", "label": "启动 MuMu 超时(秒)", "type": "number",
     "default": 90, "hint": ""},
    {"key": "timeout_mumu_stop", "group": "超时 · 收尾", "label": "关闭 MuMu 超时(秒)", "type": "number",
     "default": 90, "hint": ""},
    {"key": "timeout_maa", "group": "超时 · 收尾", "label": "MAA 超时(秒)", "type": "number",
     "default": 2400, "hint": "实测约 18 分钟"},
    {"key": "timeout_bbc", "group": "超时 · 收尾", "label": "BBC 超时(秒)", "type": "number",
     "default": 10800, "hint": "一天多把、还要等挂助战，默认 3 小时"},
    {"key": "timeout_maaend", "group": "超时 · 收尾", "label": "MaaEnd 超时(秒)", "type": "number",
     "default": 7200, "hint": "实测约 68 分钟，建议不少于 5400"},
    {"key": "timeout_endfield", "group": "超时 · 收尾", "label": "终末地进游戏超时(秒)", "type": "number",
     "default": 240, "hint": ""},
    {"key": "cleanup_kill", "group": "超时 · 收尾", "label": "收尾要关闭的进程", "type": "text",
     "default": "MaaEnd.exe,go-service.exe,cpp-algo.exe,Endfield.exe,Games.exe,GamesPerf.exe,PlatformProcess.exe",
     "hint": "英文逗号分隔的进程名"},
]

_BY_KEY = {f["key"]: f for f in FIELDS}


# ---------------------------------------------------------------- 字段元信息
def field_label(key):
    """common 键 → 中文名（报错提示用）。"""
    return (_BY_KEY.get(key) or {}).get("label", key)


def field_def(key):
    return _BY_KEY.get(key)


def grouped_fields():
    """[(组标题, [字段 dict, ...]), ...]，按 FIELDS 出现顺序分组（设置页渲染用）。"""
    groups = {}
    for f in FIELDS:
        groups.setdefault(f["group"], []).append(f)
    return list(groups.items())


def default_common():
    """全部 common 字段的默认值（路径为空）。"""
    return {f["key"]: f.get("default", "") for f in FIELDS}


# ---------------------------------------------------------------- 留空自动推导
def _derive_bbc_cwd(common):
    """BBC 工作目录：从 bbc_exe 往上找含 scripts_settings.json 的目录（找不到按 dist\\BBchannel64 约定）。"""
    exe = str(common.get("bbc_exe") or "").strip()
    if not exe:
        return ""
    p = Path(exe)
    d = p.parent if p.suffix else p  # 填的是 启动.cmd / exe → 取所在目录；填的是目录 → 用它本身
    for anc in [d, *d.parents]:
        try:
            if (anc / "scripts_settings.json").exists():
                return str(anc)
        except OSError:
            pass
    if d.name.lower() == "bbchannel64" and d.parent.name.lower() == "dist":
        return str(d.parent.parent)
    return str(d)


def _derive_maa_gui_log(common):
    exe = str(common.get("maa_exe") or "").strip()
    return str(Path(exe).parent / "debug" / "gui.log") if exe else ""


def _derive_maaend_dir(common):
    exe = str(common.get("maaend_exe") or "").strip()
    return str(Path(exe).parent) if exe else ""


_DERIVERS = {
    "bbc_cwd": _derive_bbc_cwd,
    "maa_gui_log": _derive_maa_gui_log,
    "maaend_dir": _derive_maaend_dir,
}


# ---------------------------------------------------------------- 读写与解析
def _norm_number(v, default):
    try:
        fv = float(v)
    except (TypeError, ValueError):
        return default
    if isinstance(default, float):
        return fv
    return int(fv) if fv == int(fv) else fv


def load_common(config_doc):
    """从 config.json 的整个 dict 里取 common 段：缺的 / 空字符串 → 用 FIELDS 默认值（路径默认空）。

    注意：空字符串不再回退到任何作者本机路径；路径类默认就是 ""，配合 required_missing 提示用户去设置页填。
    """
    raw = (config_doc or {}).get("common") or {}
    common = {}
    for f in FIELDS:
        key = f["key"]
        v = raw.get(key)
        if isinstance(v, str):
            v = v.strip()
        if v is None or v == "":
            v = f.get("default", "")
        if f.get("type") == "number":
            v = _norm_number(v, f.get("default", 0))
        common[key] = v
    # 留空自动推导（BBC 工作目录 / MAA gui.log / MaaEnd 目录）
    for f in FIELDS:
        src_key = f.get("derive")
        if src_key and not str(common.get(f["key"], "") or "").strip():
            fn = _DERIVERS.get(f["key"])
            if fn:
                common[f["key"]] = fn(common)
    return common


def resolve(common, field):
    """module.json 字段带 shared 时，返回 common 里对应的值；不带 shared 返回 None。"""
    key = field.get("shared")
    if not key:
        return None
    if key == "adb_address":
        port = str(common.get("adb_port") or "").strip()
        return f"127.0.0.1:{port}" if port else ""
    return common.get(key)


def required_missing(common, fields):
    """检查某步骤（module.json 的 fields）用到的必填 common 键哪些还空着。

    返回 [(common 键, 中文名), ...]（同一个键只报一次）。
    """
    missing, seen = [], set()
    for fld in fields or []:
        sk = fld.get("shared")
        if not sk or sk in seen:
            continue
        meta = _BY_KEY.get(sk)
        if not meta or not meta.get("required"):
            continue
        if not str(common.get(sk, "") or "").strip():
            missing.append((sk, meta["label"]))
            seen.add(sk)
    return missing


def ensure_config_file(config_path):
    """首次运行：config.json 不存在时从 config.example.json 复制一份（没有示例就写默认空配置）。"""
    p = Path(config_path)
    if p.exists():
        return False
    example = p.with_name(p.name.replace(".json", ".example.json"))
    if example.exists():
        shutil.copyfile(example, p)
    else:
        doc = {"common": default_common()}
        p.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return True

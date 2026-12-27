# -*- coding: utf-8 -*-
"""DailyAuto 桌面端（PySide6，MAA 风格）。

- 左侧步骤列表（勾选启用 / 状态徽标 / 点击选中）
- 右侧上：步骤说明 + 参数（直接写回 config.json）
- 右侧下：实时日志
- 底部：状态 + 开始/停止（子进程跑 orchestrator.py --events）
"""
import codecs
import html
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy,
    QStackedWidget, QVBoxLayout, QWidget,
)

from common_config import (
    ensure_config_file, grouped_fields, load_common, required_missing,
    resolve as resolve_shared,
)

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config.json"
FLOW_PATH = ROOT / "flow.json"
APP_TITLE = "DailyAuto"
APP_VER = "v0.4"
# 互斥对：FGO 搓苹果 / 刷关卡 二选一（勾了刷关卡会自动取消搓苹果，反之亦然）
EXCLUSIVE = ("fgo_apple", "fgo_stage")

BADGE = {
    "pending": ("待执行", "#f0f0f0", "#616161", "#e5e5e5"),
    "running": ("执行中", "#e8f1fb", "#0067c0", "#bcd6f2"),
    "done": ("完成", "#e9f5e9", "#0f7b0f", "#bfe0bf"),
    "skipped": ("跳过", "#f6f0e4", "#9d5d00", "#ead9b8"),
    "failed": ("失败", "#fdecea", "#c42b1c", "#f3c3bd"),
    "stopped": ("已停止", "#fdecea", "#c42b1c", "#f3c3bd"),
}


def badge_text_style(st):
    txt, bg, fg, bd = BADGE.get(st, BADGE["pending"])
    return txt, (f"background:{bg};color:{fg};border:1px solid {bd};"
                 f"border-radius:9px;padding:1px 8px;font-size:11px;")


def load_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def save_json(p, data):
    Path(p).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


STYLE = """
QWidget { font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif; font-size: 13px; color: #1b1b1b; }
QMainWindow, #central { background: #f3f3f3; }
#topbar { background: #ffffff; border-bottom: 1px solid #e5e5e5; }
#logo { background: #0067c0; color: #ffffff; border-radius: 5px; font-weight: 700; font-size: 12px; }
#appTitle { font-weight: 600; font-size: 14px; }
#appVer { color: #616161; font-size: 12px; }
QFrame#card { background: #ffffff; border: 1px solid #e5e5e5; border-radius: 8px; }
QFrame#stepRow { border: none; border-radius: 6px; background: transparent; }
QFrame#stepRow:hover { background: #f7f7f7; }
QFrame#stepRow[sel="true"] { background: #e8f1fb; }
QLabel#stepsHead { color: #616161; font-size: 12px; }
QPushButton#miniBtn { border: 1px solid #e5e5e5; background: #ffffff; border-radius: 6px; padding: 5px 10px; }
QPushButton#miniBtn:hover { background: #f7f7f7; }
QLabel#optTitle { font-weight: 600; font-size: 14px; }
QLabel#optDesc { color: #616161; font-size: 12.5px; }
QLabel#formLabel { color: #616161; }
QLineEdit, QComboBox { border: 1px solid #d4d4d4; border-radius: 5px; padding: 5px 8px; background: #ffffff; min-height: 20px; }
QLineEdit:focus, QComboBox:focus { border-color: #0067c0; }
QPlainTextEdit#log { background: #fafafa; border: 1px solid #efefef; border-radius: 6px; font-family: "Cascadia Mono", "Consolas", "Microsoft YaHei"; font-size: 12px; }
QPushButton#btnMain { background: #0067c0; color: #ffffff; border: 0; border-radius: 6px; padding: 10px 26px; font-weight: 600; font-size: 15px; min-width: 150px; }
QPushButton#btnMain:hover { background: #005ba3; }
QPushButton#btnMain[running="true"] { background: #c42b1c; }
QPushButton#btnMain[running="true"]:hover { background: #a8231a; }
QPushButton#btnMain:disabled { background: #a9c6e0; }
QLabel#statusLabel { color: #616161; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
"""


class StepRow(QFrame):
    clicked = Signal(str)

    def __init__(self, sid, name, enabled):
        super().__init__()
        self.sid = sid
        self.setObjectName("stepRow")
        self.setProperty("sel", "false")
        self.setCursor(Qt.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 7, 8, 7)
        lay.setSpacing(8)
        self.check = QCheckBox()
        self.check.setChecked(bool(enabled))
        self.check.setToolTip("是否纳入本次流程")
        self.name_lbl = QLabel(name)
        self.name_lbl.setStyleSheet("font-size:13px;")
        self.name_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.badge = QLabel()
        self.badge.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.check)
        lay.addWidget(self.name_lbl, 1)
        lay.addWidget(self.badge)
        self.set_badge("pending")

    def set_badge(self, st):
        txt, qss = badge_text_style(st)
        self.badge.setText(txt)
        self.badge.setStyleSheet(qss)

    def select(self, on):
        self.setProperty("sel", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def mousePressEvent(self, e):
        self.clicked.emit(self.sid)
        super().mousePressEvent(e)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        ensure_config_file(CONFIG_PATH)
        self.flow_doc = load_json(FLOW_PATH)
        self.config = load_json(CONFIG_PATH)
        flows = self.flow_doc.get("flows", {})
        # 界面只用 daily 这一条流程（搓苹果 / 刷关卡都是其中的步骤，互斥勾选）；选过的状态记在 flow.json
        self.flow_id = "daily" if "daily" in flows else (self.flow_doc.get("default") or next(iter(flows)))
        self.flow = flows[self.flow_id]
        self.meta = {}
        self._load_meta()

        self.rows = {}
        self.selected = self.step_ids[0] if self.step_ids else None
        self.editors = []
        self.proc = None
        self._buf = ""
        self._errbuf = ""
        # 增量 UTF-8 解码：管道按块到达时多字节汉字可能被切在两块中间，整块独立解码会变成 �
        self._dec_out = codecs.getincrementaldecoder("utf-8")("replace")
        self._dec_err = codecs.getincrementaldecoder("utf-8")("replace")
        self._proc_q = None
        self._running = False
        self._t_start = 0.0
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._drain_proc)

        self.setWindowTitle(f"{APP_TITLE} · 游戏日常助手 {APP_VER}")
        self.resize(1060, 730)
        self.setMinimumSize(940, 640)
        self._build_ui()
        for sid in self.step_ids:
            self.rows[sid].check.toggled.connect(lambda on, s=sid: self._on_toggle(s, on))
        if self.selected:
            self._select_step(self.selected)
        self._refresh_count()

    def _load_meta(self):
        """按当前 flow 刷新步骤列表与各步骤的 module.json 元数据。"""
        self.step_ids = [s["id"] for s in self.flow.get("steps", [])]
        self.meta = {}
        for sid in self.step_ids:
            mj = ROOT / "modules" / sid / "module.json"
            self.meta[sid] = load_json(mj) if mj.exists() else {"id": sid, "name": sid, "desc": "", "fields": []}

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 顶栏
        top = QWidget()
        top.setObjectName("topbar")
        tl = QHBoxLayout(top)
        tl.setContentsMargins(14, 9, 14, 9)
        tl.setSpacing(10)
        logo = QLabel("DA")
        logo.setObjectName("logo")
        logo.setFixedSize(22, 22)
        logo.setAlignment(Qt.AlignCenter)
        title = QLabel("DailyAuto 日常助手")
        title.setObjectName("appTitle")
        ver = QLabel(APP_VER)
        ver.setObjectName("appVer")
        tl.addWidget(logo)
        tl.addWidget(title)
        tl.addWidget(ver)
        tl.addStretch(1)
        self.btn_settings = QPushButton("⚙ 设置")
        self.btn_settings.setObjectName("miniBtn")
        self.btn_settings.setCursor(Qt.PointingHandCursor)
        self.btn_settings.setToolTip("装机时配一次就好的东西：FGO 包名、ADB 路径 / 端口、MuMu / MAA / MAAEnd / BBC / 终末地路径、按钮比例、超时等")
        self.btn_settings.clicked.connect(self._on_settings_btn)
        tl.addWidget(self.btn_settings)
        root.addWidget(top)

        # 页面栈：0 = 主界面，1 = 设置页（在同一个窗口里跳转，不另开窗口）
        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)

        # 主体（主界面）
        body = QWidget()
        bl = QHBoxLayout(body)
        bl.setContentsMargins(10, 10, 10, 10)
        bl.setSpacing(10)
        self.stack.addWidget(body)

        # 左侧步骤卡片
        left = QFrame()
        left.setObjectName("card")
        left.setFixedWidth(300)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(6, 8, 6, 8)
        ll.setSpacing(4)
        head = QHBoxLayout()
        head.setContentsMargins(6, 2, 6, 2)
        h1 = QLabel("执行步骤")
        h1.setObjectName("stepsHead")
        self.count_lbl = QLabel("")
        self.count_lbl.setObjectName("stepsHead")
        head.addWidget(h1)
        head.addStretch(1)
        head.addWidget(self.count_lbl)
        ll.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        holder = QWidget()
        hl = QVBoxLayout(holder)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(2)
        self.steps_holder = holder
        self.steps_layout = hl
        scroll.setWidget(holder)
        ll.addWidget(scroll, 1)
        self._populate_steps()

        foot = QHBoxLayout()
        foot.setContentsMargins(2, 2, 2, 2)
        foot.setSpacing(6)
        b_all = QPushButton("全选")
        b_all.setObjectName("miniBtn")
        b_none = QPushButton("全不选")
        b_none.setObjectName("miniBtn")
        b_all.clicked.connect(lambda: self._set_all(True))
        b_none.clicked.connect(lambda: self._set_all(False))
        foot.addWidget(b_all)
        foot.addWidget(b_none)
        ll.addLayout(foot)
        bl.addWidget(left)

        # 右侧
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(10)
        bl.addWidget(right, 1)

        # 选项卡片
        opt = QFrame()
        opt.setObjectName("card")
        ol = QVBoxLayout(opt)
        ol.setContentsMargins(14, 12, 14, 12)
        ol.setSpacing(4)
        self.opt_title = QLabel("")
        self.opt_title.setObjectName("optTitle")
        self.opt_desc = QLabel("")
        self.opt_desc.setObjectName("optDesc")
        self.opt_desc.setWordWrap(True)
        ol.addWidget(self.opt_title)
        ol.addWidget(self.opt_desc)
        self.shared_note = QLabel("")
        self.shared_note.setStyleSheet("color:#8a8a8a;font-size:11.5px;")
        self.shared_note.setWordWrap(True)
        self.shared_note.setVisible(False)
        ol.addWidget(self.shared_note)
        self.form_holder = QWidget()
        self.form_layout = QFormLayout(self.form_holder)
        self.form_layout.setContentsMargins(0, 6, 0, 0)
        self.form_layout.setSpacing(8)
        self.form_layout.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.form_layout.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        ol.addWidget(self.form_holder)
        self.opt_card = opt
        rl.addWidget(opt, 0)

        # 日志卡片
        logc = QFrame()
        logc.setObjectName("card")
        logl = QVBoxLayout(logc)
        logl.setContentsMargins(10, 8, 10, 10)
        logl.setSpacing(6)
        lh = QHBoxLayout()
        lh.setContentsMargins(2, 0, 2, 0)
        ltitle = QLabel("执行日志")
        ltitle.setStyleSheet("font-weight:600;")
        self.log_clear = QPushButton("清空")
        self.log_clear.setObjectName("miniBtn")
        self.log_clear.clicked.connect(lambda: self.log_view.clear())
        lh.addWidget(ltitle)
        lh.addStretch(1)
        lh.addWidget(self.log_clear)
        logl.addLayout(lh)
        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("log")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(5000)
        self.log_view.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        logl.addWidget(self.log_view, 1)
        rl.addWidget(logc, 1)

        # 底部操作栏
        act = QHBoxLayout()
        act.setContentsMargins(2, 0, 2, 2)
        act.setSpacing(12)
        self.status_lbl = QLabel("就绪")
        self.status_lbl.setObjectName("statusLabel")
        act.addWidget(self.status_lbl)
        act.addStretch(1)
        self.btn_main = QPushButton("开始执行")
        self.btn_main.setObjectName("btnMain")
        self.btn_main.setProperty("running", "false")
        self.btn_main.setCursor(Qt.PointingHandCursor)
        self.btn_main.clicked.connect(self._on_main_clicked)
        act.addWidget(self.btn_main)
        rl.addLayout(act)

        self.settings_page = SettingsPage(self.config)
        self.settings_page.saveRequested.connect(self._save_settings)
        self.settings_page.cancelRequested.connect(self._cancel_settings)
        self.stack.addWidget(self.settings_page)

    def _populate_steps(self):
        """按当前 flow 重建左侧步骤列表。"""
        lay = self.steps_layout
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self.rows = {}
        for s in self.flow.get("steps", []):
            sid = s["id"]
            meta = self.meta.get(sid) or {"id": sid, "name": sid, "desc": "", "fields": []}
            row = StepRow(sid, meta.get("name", sid), s.get("enabled", True))
            row.clicked.connect(self._select_step)
            self.rows[sid] = row
            lay.addWidget(row)
        lay.addStretch(1)
        self._refresh_count()

    def _refresh_count(self):
        n = sum(1 for s in self.flow["steps"] if s.get("enabled", True))
        self.count_lbl.setText(f"{n}/{len(self.step_ids)} 启用")

    # ---------------------------------------------------------------- 步骤选择 / 参数
    def _select_step(self, sid):
        if not sid:
            return
        self.selected = sid
        for k, row in self.rows.items():
            row.select(k == sid)
        meta = self.meta.get(sid) or {"id": sid, "name": sid, "desc": "", "fields": []}
        self.opt_title.setText(meta.get("name", sid))
        self.opt_desc.setText(meta.get("desc", ""))
        # 清空旧表单
        while self.form_layout.rowCount():
            self.form_layout.removeRow(0)
        self.editors = []
        params = self._params_of(sid)
        has_shared = False
        for f in meta.get("fields", []):
            if f.get("shared"):
                has_shared = True
                continue
            if f.get("hidden"):
                continue
            key = f["key"]
            val = params.get(key, f.get("default"))
            editor, kind = self._make_editor(sid, f, val)
            lbl = QLabel(f.get("label", key))
            lbl.setObjectName("formLabel")
            if f.get("hint"):
                # 控件 + 说明包在同一个竖向容器里，避免 QFormLayout 对换行说明文字高度估算偏小
                cell = QWidget()
                cv = QVBoxLayout(cell)
                cv.setContentsMargins(0, 0, 0, 0)
                cv.setSpacing(2)
                cv.addWidget(editor)
                hint = QLabel(f["hint"])
                hint.setStyleSheet("color:#8a8a8a;font-size:11.5px;")
                hint.setWordWrap(False)
                hint.setToolTip(f["hint"])
                cv.addWidget(hint)
                self.form_layout.addRow(lbl, cell)
            else:
                self.form_layout.addRow(lbl, editor)
            self.editors.append((key, editor, kind, f))
        if not self.editors:
            self.shared_note.setText("这个步骤没有需要你改的东西 —— 路径 / 包名 / 超时等都在右上角「⚙ 设置」里配好了。")
            self.shared_note.setVisible(True)
        elif has_shared:
            self.shared_note.setText("其它参数（路径 / 包名 / 超时等）已在右上角「⚙ 设置」里统一配置，这里只留平时可能要换的选项。")
            self.shared_note.setVisible(True)
        else:
            self.shared_note.setVisible(False)

    def _params_of(self, sid):
        common = load_common(self.config)
        out = {}
        for f in self.meta[sid].get("fields", []):
            sv = resolve_shared(common, f)
            out[f["key"]] = sv if sv is not None else f.get("default")
        out.update(self.config.get(sid, {}))
        return out

    def _field_options(self, f):
        """下拉框选项：优先 fields[].options；否则从 options_file（如 fgo_common/stages.json）读取。"""
        if f.get("options"):
            return list(f["options"])
        src = f.get("options_file")
        if not src:
            return []
        try:
            doc = load_json(ROOT / src)
        except Exception as e:
            self.append_log(f"读取下拉选项文件失败 {src}: {e}", "err")
            return []
        items = doc.get("stages", doc) if isinstance(doc, dict) else doc
        out = []
        if isinstance(items, list):
            for it in items:
                if isinstance(it, dict):
                    name = it.get("name")
                    if name:
                        out.append(name)
                elif isinstance(it, str):
                    out.append(it)
        return out

    def _make_editor(self, sid, f, val):
        key = f["key"]
        if f.get("type") == "select":
            cb = QComboBox()
            opts = [str(o) for o in self._field_options(f)]
            cb.addItems(opts)
            if val is None and opts:
                val = opts[0]
            i = cb.findText(str(val))
            if i >= 0:
                cb.setCurrentIndex(i)
            cb.currentTextChanged.connect(lambda text, s=sid, k=key: self._save_param(s, k, text))
            return cb, "select"
        le = QLineEdit("" if val is None else str(val))
        le.editingFinished.connect(lambda s=sid, k=key, e=le, fld=f: self._on_edit_done(s, k, e, fld))
        return le, f.get("type", "text")

    def _on_edit_done(self, sid, key, editor, field):
        text = editor.text().strip()
        typ = field.get("type", "text")
        default = field.get("default")
        if typ == "number":
            try:
                if isinstance(default, float):
                    value = float(text)
                else:
                    value = int(float(text))
            except ValueError:
                editor.setText(str(self._params_of(sid).get(key, default)))
                return
        else:
            value = text
        self._save_param(sid, key, value)

    def _save_param(self, sid, key, value):
        self.config.setdefault(sid, {})[key] = value
        try:
            doc = load_json(CONFIG_PATH)
            doc.setdefault(sid, {})[key] = value
            self.config = doc
            save_json(CONFIG_PATH, doc)
        except Exception as e:
            self.append_log(f"保存 config.json 失败: {e}", "err")

    def _on_toggle(self, sid, on):
        # 搓苹果 / 刷关卡互斥：勾上一个就取消另一个
        if on and sid in EXCLUSIVE:
            for other in EXCLUSIVE:
                if other != sid and other in self.rows and self.rows[other].check.isChecked():
                    self.rows[other].check.blockSignals(True)
                    self.rows[other].check.setChecked(False)
                    self.rows[other].check.blockSignals(False)
        # 把当前所有勾选状态写回 flow.json（下次打开记住上次选择）
        states = {k: row.check.isChecked() for k, row in self.rows.items()}
        for s in self.flow["steps"]:
            s["enabled"] = bool(states.get(s["id"], s.get("enabled", True)))
        try:
            doc = load_json(FLOW_PATH)
            flow = doc.get("flows", {}).get(self.flow_id, {})
            for s in flow.get("steps", []):
                if s.get("id") in states:
                    s["enabled"] = bool(states[s["id"]])
            save_json(FLOW_PATH, doc)
            self.flow_doc = doc
        except Exception as e:
            self.append_log(f"保存 flow.json 失败: {e}", "err")
        self._refresh_count()

    def _set_all(self, on):
        for sid, row in self.rows.items():
            row.check.blockSignals(True)
            # 全选时 FGO 两项仍默认搓苹果（互斥）
            row.check.setChecked(bool(on) and sid != "fgo_stage")
            row.check.blockSignals(False)
        self._on_toggle(None, False)

    # ---------------------------------------------------------------- 设置页（窗口内跳转）
    def _on_settings_btn(self):
        if self.stack.currentIndex() == 1:
            self._cancel_settings()
        else:
            self._enter_settings()

    def _enter_settings(self):
        if self._running:
            self.append_log("运行中不能修改设置，先停止流程。", "warn")
            return
        self.settings_page.load(self.config)
        self.stack.setCurrentIndex(1)
        self.btn_settings.setText("← 返回")
        self.status_lbl.setText("设置 · 公用参数")

    def _leave_settings(self):
        self.settings_page.clear_marks()
        self.stack.setCurrentIndex(0)
        self.btn_settings.setText("⚙ 设置")
        self.status_lbl.setText("就绪")

    def _cancel_settings(self):
        self._leave_settings()

    def _save_settings(self, common):
        try:
            doc = load_json(CONFIG_PATH)
            doc["common"] = common
            save_json(CONFIG_PATH, doc)
            self.config = doc
            self.append_log("设置已保存：公用参数已更新", "ok")
        except Exception as e:
            self.append_log(f"保存 config.json 失败: {e}", "err")
        if self.selected:
            self._select_step(self.selected)
        self._leave_settings()

    # ---------------------------------------------------------------- 日志
    def append_log(self, msg, level="info", prefix=None):
        colors = {"info": "#1b1b1b", "ok": "#0f7b0f", "warn": "#9d5d00", "err": "#c42b1c", "raw": "#616161"}
        c = colors.get(level, "#1b1b1b")
        ts = time.strftime("%H:%M:%S")
        pre = f'<span style="color:#9a9a9a">[{ts}]</span> '
        if prefix:
            pre += f'<span style="color:#0067c0">[{html.escape(prefix)}]</span> '
        body = html.escape(str(msg)).replace("\n", "<br>")
        self.log_view.appendHtml(f'{pre}<span style="color:{c}">{body}</span>')
        sb = self.log_view.verticalScrollBar()
        sb.setValue(sb.maximum())

    # ---------------------------------------------------------------- 运行控制
    def _on_main_clicked(self):
        if self._running:
            self._stop_run()
        else:
            self._start_run()

    def _set_running(self, on):
        self._running = on
        self.btn_settings.setEnabled(not on)
        self.btn_main.setText("停止" if on else "开始执行")
        self.btn_main.setProperty("running", "true" if on else "false")
        self.btn_main.style().unpolish(self.btn_main)
        self.btn_main.style().polish(self.btn_main)
        self.btn_main.update()

    def _missing_setup(self, step_ids):
        """启用的步骤里，哪些必填设置（common 必填项）还是空的。返回 [(sid, 步骤名, [(键, 中文名)])]。"""
        common = load_common(self.config)
        out = []
        for sid in step_ids:
            meta = self.meta.get(sid) or {}
            miss = required_missing(common, meta.get("fields", []))
            if miss:
                out.append((sid, meta.get("name", sid), miss))
        return out

    def _start_run(self):
        enabled = [s["id"] for s in self.flow["steps"] if s.get("enabled", True)]
        if not enabled:
            self.append_log("没有启用的步骤，先在左侧勾选。", "warn")
            return
        missing = self._missing_setup(enabled)
        if missing:
            lines, keys = [], []
            for sid, name, miss in missing:
                labels = "、".join(lbl for _, lbl in miss)
                keys += [k for k, _ in miss]
                self.append_log(f"{name}：还有设置没填 → {labels}", "err")
                lines.append(f"· {name}：{labels}")
            self._enter_settings()
            self.settings_page.mark_missing(keys)
            QMessageBox.information(
                self, "还差几项设置",
                "下面这些还没填，填好再点「开始执行」：\n\n" + "\n".join(lines)
                + "\n\n已打开「⚙ 设置」页，红框里的就是没填的项。",
            )
            return
        for sid, row in self.rows.items():
            row.set_badge("pending")
        self._buf = ""
        self._errbuf = ""
        self._dec_out.reset()
        self._dec_err.reset()
        self._t_start = time.time()
        py = ROOT / ".venv" / "Scripts" / "pythonw.exe"
        if not py.exists():
            py = Path(sys.executable)
        orch = str(ROOT / "orchestrator.py")
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        env.setdefault("OPENBLAS_NUM_THREADS", "1")
        self.append_log("—— 开始执行 ——", "raw")
        # 用 subprocess.Popen + CREATE_NO_WINDOW 启动编排器（不弹黑框），输出由后台线程读入队列、
        # 在 GUI 线程里消费。注意：之前“import maafw 卡死”的根因是子进程里阻塞读 stdin 的线程
        # 导致 numpy/OpenBLAS 加载死锁（见 orchestrator._stdin_watcher 注释），与启动方式无关。
        creationflags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
        q = queue.Queue()
        self._proc_q = q
        try:
            proc = subprocess.Popen(
                [str(py), orch, "--events", "--flow", self.flow_id],
                cwd=str(ROOT), env=env, stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                creationflags=creationflags,
            )
        except Exception as e:
            self.append_log(f"无法启动编排进程: {e}", "err")
            self._finish_run("failed")
            return
        self.proc = proc

        def _read_out():
            try:
                for raw in iter(proc.stdout.readline, b""):
                    q.put(("out", raw))
            except Exception:
                pass

        def _read_err():
            try:
                while True:
                    chunk = proc.stderr.read(4096)
                    if not chunk:
                        break
                    q.put(("err", chunk))
            except Exception:
                pass

        def _wait_exit():
            code = proc.wait()
            for th in (t_out, t_err):
                th.join(timeout=2.0)
            q.put(("exit", code))

        t_out = threading.Thread(target=_read_out, daemon=True)
        t_err = threading.Thread(target=_read_err, daemon=True)
        t_out.start()
        t_err.start()
        threading.Thread(target=_wait_exit, daemon=True).start()
        self._poll_timer.start(80)
        self._set_running(True)
        self.status_lbl.setText("运行中 …")

    def _drain_proc(self):
        """在 GUI 线程里消费子进程输出（子进程的读取线程只往队列里塞）。"""
        q = self._proc_q
        if q is None:
            return
        exit_code = None
        try:
            while True:
                kind, payload = q.get_nowait()
                if kind == "out":
                    self._take_stdout_bytes(payload)
                elif kind == "err":
                    self._errbuf += self._dec_err.decode(payload)
                    if len(self._errbuf) > 30000:
                        self._errbuf = self._errbuf[-30000:]
                elif kind == "exit":
                    exit_code = payload
        except queue.Empty:
            pass
        if exit_code is not None:
            self._poll_timer.stop()
            self._proc_q = None
            self.proc = None
            if self._running:
                self._finish_run("ok" if exit_code == 0 else "failed")

    def _stop_run(self):
        if self.proc and self.proc.poll() is None:
            self.append_log("请求停止：等当前模块尽快收尾 …", "warn")
            self.status_lbl.setText("正在停止 …")
            try:
                self.proc.stdin.write(b"stop\n")
                self.proc.stdin.flush()
            except Exception:
                pass
            self.btn_main.setEnabled(False)
            QTimer.singleShot(8000, self._force_kill_if_needed)

    def _force_kill_if_needed(self):
        if self.proc and self.proc.poll() is None:
            self.append_log("模块未响应停止，强制结束编排进程。", "warn")
            try:
                self.proc.kill()
            except Exception:
                pass

    def _take_stdout_bytes(self, data):
        self._buf += self._dec_out.decode(data)
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except Exception:
                self.append_log(line, "raw")
                continue
            self._handle_event(ev)

    def _handle_event(self, ev):
        kind = ev.get("event")
        if kind == "run_start":
            self.append_log(f"流程开始：{ev.get('name', '')}", "info")
            for sid, row in self.rows.items():
                if sid not in ev.get("steps", []):
                    row.set_badge("skipped")
        elif kind == "step_start":
            sid = ev.get("id")
            if sid in self.rows:
                self.rows[sid].set_badge("running")
            self.append_log(f"开始：{ev.get('name', sid)}", "info", prefix=sid)
        elif kind == "log":
            self.append_log(ev.get("msg", ""), ev.get("level", "info"), prefix=ev.get("id"))
        elif kind == "step_end":
            sid = ev.get("id")
            st = ev.get("status", "done")
            if sid in self.rows:
                self.rows[sid].set_badge(st)
            mark = {"done": "✔", "skipped": "→", "failed": "✘", "stopped": "■"}.get(st, "")
            word = {"done": "完成", "skipped": "跳过", "failed": "失败", "stopped": "已停止"}.get(st, st)
            msg = f"{mark} {word}（{ev.get('seconds', 0):.1f}s）"
            if ev.get("summary"):
                msg += f"：{ev['summary']}"
            lvl = {"done": "ok", "skipped": "warn", "failed": "err", "stopped": "warn"}.get(st, "info")
            self.append_log(msg, lvl, prefix=sid)
        elif kind == "run_end":
            self._finish_run(ev.get("status", "ok"), ev.get("seconds"))

    def _finish_run(self, status, seconds=None):
        self._set_running(False)
        self.btn_main.setEnabled(True)
        dt = time.time() - self._t_start if seconds is None else seconds
        word = {"ok": "全部完成", "failed": "有步骤失败", "stopped": "已停止"}.get(status, status)
        self.status_lbl.setText(f"{word}（{dt:.0f}s）")
        lvl = {"ok": "ok", "failed": "err", "stopped": "warn"}.get(status, "info")
        self.append_log(f"—— 流程结束：{word}，耗时 {dt:.0f}s ——", lvl)
        if self._errbuf.strip() and status != "ok":
            tail = "\n".join(self._errbuf.strip().splitlines()[-8:])
            self.append_log("编排进程 stderr 末尾：\n" + tail, "raw")
        self.proc = None

    # ---------------------------------------------------------------- 关闭窗口
    def closeEvent(self, e):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.stdin.write(b"stop\n")
                self.proc.stdin.flush()
                self.proc.wait(timeout=4)
            except Exception:
                pass
            if self.proc.poll() is None:
                try:
                    self.proc.kill()
                except Exception:
                    pass
        e.accept()


class SettingsPage(QWidget):
    """设置页（嵌在主窗口里，不另开窗口）：装机时配一次就好的公用参数，写回 config.json 的 common 段。"""

    saveRequested = Signal(dict)
    cancelRequested = Signal()

    def __init__(self, config_doc):
        super().__init__()
        self.edits = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 10)
        lay.setSpacing(10)

        head = QHBoxLayout()
        t = QLabel("设置 · 公用参数")
        t.setObjectName("optTitle")
        sub = QLabel("换机器 / 重装才需要改的东西都在这里；每个步骤面板只留平时可能要换的玩法选项（如关卡）。")
        sub.setObjectName("optDesc")
        sub.setWordWrap(True)
        b_def = QPushButton("恢复默认")
        b_def.setObjectName("miniBtn")
        b_def.setCursor(Qt.PointingHandCursor)
        b_def.clicked.connect(self._restore_defaults)
        head.addWidget(t)
        head.addSpacing(10)
        head.addWidget(sub, 1)
        head.addWidget(b_def)
        lay.addLayout(head)

        self.warn_lbl = QLabel("")
        self.warn_lbl.setStyleSheet("color:#c42b1c;font-size:12px;")
        self.warn_lbl.setWordWrap(True)
        self.warn_lbl.setVisible(False)
        lay.addWidget(self.warn_lbl)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        holder = QWidget()
        vl = QVBoxLayout(holder)
        vl.setContentsMargins(0, 0, 4, 0)
        vl.setSpacing(10)
        for title, fields in grouped_fields():
            card = QFrame()
            card.setObjectName("card")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 10, 14, 12)
            cl.setSpacing(6)
            ct = QLabel(title)
            ct.setStyleSheet("font-weight:600;")
            cl.addWidget(ct)
            form = QFormLayout()
            form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
            form.setHorizontalSpacing(14)
            form.setVerticalSpacing(6)
            for f in fields:
                key = f["key"]
                if f.get("type") == "select":
                    w = QComboBox()
                    w.addItems([str(o) for o in (f.get("options") or [])])
                else:
                    w = QLineEdit()
                    if f.get("required"):
                        w.setPlaceholderText("必填，还没填")
                    elif f.get("derive"):
                        w.setPlaceholderText("留空自动推导")
                label = f.get("label", key)
                hint = f.get("hint") or ""
                lbl = QLabel(label)
                lbl.setObjectName("formLabel")
                lbl.setMinimumWidth(160)
                if hint:
                    # 输入框 + 说明文字包在同一个竖向容器里，避免 QFormLayout 对换行说明文字高度估算偏小
                    cell = QWidget()
                    cv = QVBoxLayout(cell)
                    cv.setContentsMargins(0, 0, 0, 0)
                    cv.setSpacing(2)
                    cv.addWidget(w)
                    h = QLabel(hint)
                    h.setStyleSheet("color:#8a8a8a;font-size:11.5px;")
                    h.setWordWrap(True)
                    cv.addWidget(h)
                    form.addRow(lbl, cell)
                else:
                    form.addRow(lbl, w)
                self.edits[key] = (w, f)
            cl.addLayout(form)
            vl.addWidget(card)
        vl.addStretch(1)
        scroll.setWidget(holder)
        lay.addWidget(scroll, 1)

        foot = QHBoxLayout()
        foot.setContentsMargins(0, 2, 0, 2)
        foot.addStretch(1)
        b_cancel = QPushButton("取消")
        b_cancel.setObjectName("miniBtn")
        b_cancel.setCursor(Qt.PointingHandCursor)
        b_cancel.clicked.connect(self.cancelRequested.emit)
        b_save = QPushButton("保存并返回")
        b_save.setObjectName("btnMain")
        b_save.setCursor(Qt.PointingHandCursor)
        b_save.clicked.connect(self._on_save)
        foot.addWidget(b_cancel)
        foot.addWidget(b_save)
        lay.addLayout(foot)
        self.load(config_doc)

    def load(self, config_doc):
        """按 config.json 的原始值回填（留空的自动推导项保持空，显示占位提示；运行时再推导）。"""
        self.clear_marks()
        raw = (config_doc or {}).get("common") or {}
        for key, (w, f) in self.edits.items():
            v = raw.get(key)
            if isinstance(v, str):
                v = v.strip()
            if v is None or v == "":
                v = f.get("default", "")
            if f.get("type") == "select":
                w.setCurrentText("" if v is None else str(v))
            else:
                w.setText("" if v is None else str(v))

    def _restore_defaults(self):
        self.clear_marks()
        for key, (w, f) in self.edits.items():
            v = f.get("default", "")
            if f.get("type") == "select":
                w.setCurrentText("" if v is None else str(v))
            else:
                w.setText("" if v is None else str(v))

    def mark_missing(self, keys):
        """把还空着的必填项标红，并在页头列出中文名。"""
        keys = set(keys or [])
        self.clear_marks()
        if not keys:
            return
        names = []
        for key, (w, f) in self.edits.items():
            if key not in keys:
                continue
            w.setStyleSheet("border:1px solid #c42b1c;")
            names.append(f.get("label", key))
        if names:
            self.warn_lbl.setText("还没填：" + "、".join(names))
            self.warn_lbl.setVisible(True)

    def clear_marks(self):
        for w, _f in self.edits.values():
            w.setStyleSheet("")
        self.warn_lbl.setText("")
        self.warn_lbl.setVisible(False)

    def _on_save(self):
        common = {}
        for key, (w, f) in self.edits.items():
            typ = f.get("type", "text")
            if typ == "select":
                common[key] = w.currentText().strip()
                continue
            text = w.text().strip()
            if typ == "number":
                try:
                    fv = float(text)
                    if "." in text or isinstance(f.get("default"), float):
                        text = fv
                    else:
                        text = int(fv)
                except ValueError:
                    QMessageBox.warning(self, "设置", f"「{f.get('label', key)}」需要填数字。")
                    w.setFocus()
                    return
            common[key] = text
        # 必填项还空着：先列清单确认，避免一保存才发现某步骤跑不了
        effective = load_common({"common": common})
        missing = [(key, f.get("label", key)) for key, (_w, f) in self.edits.items()
                   if f.get("required") and not str(effective.get(key, "") or "").strip()]
        if missing:
            ret = QMessageBox.question(
                self, "还有必填项没填",
                "这些还空着：\n\n" + "\n".join(f"· {label}" for _k, label in missing)
                + "\n\n对应的步骤会无法运行。要先保存吗？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if ret != QMessageBox.Yes:
                self.mark_missing([k for k, _ in missing])
                return
        self.saveRequested.emit(common)


def _bring_to_front(w):
    """启动后把窗口置顶亮一下再取消置顶，免得被别的窗口挡住、让人以为没打开。"""
    def _top():
        w.raise_()
        w.activateWindow()
        try:
            import ctypes

            h = int(w.winId())
            u = ctypes.windll.user32
            u.ShowWindow(h, 9)  # SW_RESTORE
            u.SetWindowPos(h, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # TOPMOST
            u.SetForegroundWindow(h)
            u.SetFocus(h)

            def _untop():
                try:
                    u.SetForegroundWindow(h)
                    u.SetWindowPos(h, -2, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # NOTOPMOST
                except Exception:
                    pass

            QTimer.singleShot(1200, _untop)
        except Exception:
            pass

    QTimer.singleShot(0, _top)


def _activate_existing():
    """已有实例在跑时，把它的窗口带到前台并返回 True。"""
    try:
        import winutil
        ws = [w for w in winutil.enum_windows() if w.title.startswith("DailyAuto")]
        if ws:
            winutil.activate(max(ws, key=lambda w: w.area).hwnd, tries=3)
            return True
    except Exception:
        pass
    return False


def main():
    from PySide6.QtCore import QLockFile, QDir
    lock = QLockFile(str(Path(QDir.tempPath()) / "DailyAuto.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        _activate_existing()
        return

    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    f = QFont("Microsoft YaHei UI", 10)
    app.setFont(f)
    w = MainWindow()
    w.show()
    _bring_to_front(w)
    code = app.exec()
    lock.unlock()
    sys.exit(code)


if __name__ == "__main__":
    main()

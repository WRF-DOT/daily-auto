# -*- coding: utf-8 -*-
"""DailyAuto 桌面端（PySide6，MAA 风格）。

- 左侧步骤列表（勾选启用 / 状态徽标 / 点击选中）
- 右侧上：步骤说明 + 参数（直接写回 config.json）
- 右侧下：实时日志
- 底部：状态 + 开始/停止（子进程跑 orchestrator.py --events）
"""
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
    QApplication, QCheckBox, QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QMainWindow, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy,
    QVBoxLayout, QWidget,
)

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config.json"
FLOW_PATH = ROOT / "flow.json"
APP_TITLE = "DailyAuto"
APP_VER = "v0.1"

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
        self.flow_doc = load_json(FLOW_PATH)
        self.config = load_json(CONFIG_PATH)
        self.flow_id = self.flow_doc.get("default") or next(iter(self.flow_doc["flows"]))
        self.flow = self.flow_doc["flows"][self.flow_id]
        self.step_ids = [s["id"] for s in self.flow.get("steps", [])]
        self.meta = {}
        for sid in self.step_ids:
            mj = ROOT / "modules" / sid / "module.json"
            self.meta[sid] = load_json(mj) if mj.exists() else {"id": sid, "name": sid, "desc": "", "fields": []}

        self.rows = {}
        self.selected = self.step_ids[0] if self.step_ids else None
        self.editors = []
        self.proc = None
        self._buf = ""
        self._errbuf = ""
        self._proc_q = None
        self._running = False
        self._t_start = 0.0
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._drain_proc)

        self.setWindowTitle(f"{APP_TITLE} · 游戏日常助手 {APP_VER}")
        self.resize(1060, 730)
        self.setMinimumSize(940, 640)
        self._build_ui()
        self._select_step(self.selected)
        for sid in self.step_ids:
            self.rows[sid].check.toggled.connect(lambda on, s=sid: self._on_toggle(s, on))
        self._refresh_count()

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
        flow_lbl = QLabel(f"流程：{self.flow.get('name', self.flow_id)}")
        flow_lbl.setObjectName("appVer")
        tl.addWidget(flow_lbl)
        root.addWidget(top)

        # 主体
        body = QWidget()
        bl = QHBoxLayout(body)
        bl.setContentsMargins(10, 10, 10, 10)
        bl.setSpacing(10)
        root.addWidget(body, 1)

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
        for s in self.flow.get("steps", []):
            sid = s["id"]
            row = StepRow(sid, self.meta[sid].get("name", sid), s.get("enabled", True))
            row.clicked.connect(self._select_step)
            self.rows[sid] = row
            hl.addWidget(row)
        hl.addStretch(1)
        scroll.setWidget(holder)
        ll.addWidget(scroll, 1)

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
        meta = self.meta[sid]
        self.opt_title.setText(meta.get("name", sid))
        self.opt_desc.setText(meta.get("desc", ""))
        # 清空旧表单
        while self.form_layout.rowCount():
            self.form_layout.removeRow(0)
        self.editors = []
        params = self._params_of(sid)
        for f in meta.get("fields", []):
            key = f["key"]
            val = params.get(key, f.get("default"))
            editor, kind = self._make_editor(sid, f, val)
            lbl = QLabel(f.get("label", key))
            lbl.setObjectName("formLabel")
            self.form_layout.addRow(lbl, editor)
            if f.get("hint"):
                hint = QLabel(f["hint"])
                hint.setStyleSheet("color:#8a8a8a;font-size:11.5px;")
                hint.setWordWrap(True)
                self.form_layout.addRow(QLabel(""), hint)
            self.editors.append((key, editor, kind, f))

    def _params_of(self, sid):
        out = {}
        for f in self.meta[sid].get("fields", []):
            out[f["key"]] = f.get("default")
        out.update(self.config.get(sid, {}))
        return out

    def _make_editor(self, sid, f, val):
        key = f["key"]
        if f.get("type") == "select":
            cb = QComboBox()
            cb.addItems([str(o) for o in f.get("options", [])])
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
        for s in self.flow["steps"]:
            if s["id"] == sid:
                s["enabled"] = bool(on)
        try:
            # 重新读盘后只改这一个开关，避免把别处新增的 flow 覆盖掉
            doc = load_json(FLOW_PATH)
            flow = doc.get("flows", {}).get(self.flow_id, {})
            for s in flow.get("steps", []):
                if s.get("id") == sid:
                    s["enabled"] = bool(on)
                    break
            save_json(FLOW_PATH, doc)
        except Exception as e:
            self.append_log(f"保存 flow.json 失败: {e}", "err")
        self._refresh_count()

    def _set_all(self, on):
        for row in self.rows.values():
            row.check.setChecked(on)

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
        self.btn_main.setText("停止" if on else "开始执行")
        self.btn_main.setProperty("running", "true" if on else "false")
        self.btn_main.style().unpolish(self.btn_main)
        self.btn_main.style().polish(self.btn_main)
        self.btn_main.update()

    def _start_run(self):
        enabled = [s["id"] for s in self.flow["steps"] if s.get("enabled", True)]
        if not enabled:
            self.append_log("没有启用的步骤，先在左侧勾选。", "warn")
            return
        for sid, row in self.rows.items():
            row.set_badge("pending")
        self._buf = ""
        self._errbuf = ""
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
                    self._errbuf += payload.decode("utf-8", "ignore")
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
        self._buf += data.decode("utf-8", "replace")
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
    code = app.exec()
    lock.unlock()
    sys.exit(code)


if __name__ == "__main__":
    main()

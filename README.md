# DailyAuto · 游戏日常一键助手 v0.1

Windows 桌面小工具（PySide6 图形界面）：点一下「开始执行」，按顺序自动完成三款游戏的每日任务，全程无需盯着。

```
启动 MuMu → FGO 搓苹果 → 明日方舟 + MAA → 关闭 MuMu → 启动终末地 → MAAEnd 全套日常 → 收尾清理
```

实测一整轮 **47 分钟 ~ 1 小时 45 分钟**（2026-12-26 实测 47 分钟，其中 MAA 约 13~18 分钟、MaaEnd 约 30~68 分钟，取决于当日任务耗时），跑完后无残留进程。
本项目只包含「编排 + 点击 + 识别」的胶水代码，不包含游戏本体，也不包含 MAA / MaaEnd 本身。

> 仅供个人学习自用。使用自动化脚本存在账号风险，请自行评估。

---

## 1. 流程一览

| # | 步骤 id | 做什么 | 成功判定 | 实测耗时 |
|---|---------|--------|----------|----------|
| 1 | `mumu_start` | 用 MuMuManager 启动 MuMu 实例 1，等 Android 启动完成、ADB 端口就绪 | `getprop sys.boot_completed=1` 且能 adb shell | 5~70s（冷启动更久） |
| 2 | `fgo_apple` | 启动 FGO（官服/渠道服均可，包名走配置）→ 关各类弹窗 → 主界面点体力加号 → 兑换青铜树苗 → 加号拉满 → 交换 → 关闭成功提示 → 关闭 FGO | 走到节点 `完成_关闭FGO`；体力不足(AP<40)走 `步骤_检查体力不足` → 标记 **skipped** 跳过 | 10~80s |
| 3 | `ark_maa` | 清残留 adb → 启动 MAA → 等窗口就绪且自检完成 → 点「Link Start!」→ 等全部任务完成 → 关 MAA、强停方舟 | MAA 日志出现「任务已全部完成！」 | 13~18 分钟 |
| 4 | `mumu_stop` | 关闭 MuMu 实例，为终末地让出屏幕/内存 | 实例完全退出 | ~5s |
| 5 | `endfield_launch` | 启动鹰角启动器 → 点右下角「开始游戏」→ 等终末地窗口 → 等 Loading → 标题画面点屏幕中心进入游戏 | 主窗口出现并点击完成 | ~90s |
| 6 | `maaend_run` | 启动 MaaEnd → 找主窗、等 5s 后置顶 → 点底部「开始任务」→ 等 16 个任务全部完成 | MaaEnd 日志出现 `tasks-completed` | 30~68 分钟 |
| 7 | `cleanup` | 结束 MaaEnd / go-service / cpp-algo / Endfield / Games / GamesPerf / PlatformProcess 残留进程 | 列表内进程全部不存在 | ~15s |

其中 `fgo_apple` 是独立封装的模块（`modules/fgo_apple/`），以后想单独分享「FGO 搓苹果」也只需拷走这个目录。

---

## 2. 环境要求

- **系统**：Windows 10 / 11 64 位（需要管理员权限完成首次初始化）
- **Python**：3.13（其他 3.10+ 理论上可用，未实测）
- **Python 依赖**：见 `requirements.txt`
- **模拟器**：MuMu 模拟器 12
  - 实例索引 **1**，分辨率 **1920×1080**（FGO 识别 pipeline 按长边 1280 缩放的 1280×720 画面制作）
  - ADB 端口：由 MuMu 自动分配（本机为 16416，`config.json` 中可改）
- **游戏**（都需已登录、已有日常进度）：
  - FGO：**官服（B 服）** 包名 `com.bilibili.fatego`，或 **vivo 渠道服** 包名 `com.bilibili.fgo.vivo`
    - 在 `config.json` → `fgo_apple.package` 填对应包名即可（运行时会覆盖 pipeline 里的启动/关闭节点，不用改 pipeline JSON）
    - 本机默认填的是 vivo 渠道服；给官服好友用就改成 `com.bilibili.fatego`
  - 明日方舟（官服），包名 `com.hypergryph.arknights`
  - 终末地（通过鹰角启动器启动）
- **外部工具**（自行安装，路径写进 `config.json`）：
  - **MAA** v4.24.0：已在 MAA 里配好 MuMu 连接（「MuMu 模拟器 (16416) - 官服」）和要跑的日常任务队列
  - **MaaEnd** v3.2.0（自更新至 v3.7.0）：已配好 Win32-Front 截图方式与终末地「全套日常」预设；**需要管理员权限运行**
  - 鹰角启动器：`Launcher.exe`（本机在 `D:\三角\Hypergryph Launcher\`）

> 所有本机专属路径都在 `config.json` 里（用户名、盘符、安装目录），换机器后请先在界面右侧改好。

---

## 3. 安装

```bat
cd daily-auto
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

然后 **右键 `setup_task.bat` → 以管理员身份运行**（只需一次）：

1. 注册最高权限的 Windows 计划任务 `FGOAuto`（交互式登录用户、`RunLevel Highest`、不限运行时长）；
2. 在桌面创建快捷方式「DailyAuto 日常助手」，双击它通过 `schtasks /run /tn FGOAuto` 启动界面 —— 以管理员身份运行且 **0 次 UAC 弹窗**（MaaEnd 要求管理员权限）。
3. 以后每天直接双击桌面快捷方式即可。

其他启动方式：

- `run_app.bat`：直接启动图形界面（若当前不是管理员，MaaEnd 那步可能弹 UAC 或失败）；
- `run_all.bat`：无界面在命令行跑一遍完整流程（调试用）。

---

## 4. 使用

图形界面分三块：

- **左侧步骤列表**：显示每一步状态徽标（待执行 / 执行中 / 完成 / 跳过 / 失败）。每步前面的勾选框控制是否启用（写回 `flow.json`）。
- **右侧上方**：选中步骤的说明与参数表单，改动即时写回 `config.json`。
- **右侧下方 + 底部**：实时日志、状态与「开始执行 / 停止」按钮。停止会立刻中断当前步骤（FGO 会顺带关闭游戏收尾）。

命令行也可以直接跑：

```bat
.venv\Scripts\python.exe orchestrator.py                 :: 跑默认流程 daily
.venv\Scripts\python.exe orchestrator.py --flow daily    :: 指定流程
.venv\Scripts\python.exe orchestrator.py --list          :: 列出所有流程与步骤
```

每次运行的日志会追加保存在 `logs\YYYY-MM-DD.log`（含每步耗时、经过节点、失败原因）。

---

## 5. 各步骤细节

### 5.1 `mumu_start`
- 用 `MuMuManager.exe info -v 1` / `control -v 1 launch` 启动实例，轮询 Android `sys.boot_completed` 与 ADB 端口。
- 若残留的 `MuMuNxMain.exe` 导致 launch 返回 0 但实例没起来，会自动杀掉残留进程重新 launch（25s 未起来才触发）。
- 参数：`manager`（MuMuManager 路径）、`index`（实例索引）、`port`（ADB 端口，仅校验用）、`timeout`。

### 5.2 `fgo_apple`（MaaFramework Pipeline）
- 识别与点击由 MaaFw（`maafw` 管线）完成，资源在 `modules/fgo_apple/resource/`：
  - `image/`：模板截图（关闭按钮、加号、树苗、交换、行动力不足提示等 16 张）
  - `pipeline/fgo_apple.json`：节点流程
- 主干节点：`FGO_搓苹果`(StartApp) → 若干 `[JumpBack]` 弹窗处理器（`步骤_引导点击`、`步骤_关闭vivo弹窗`、`步骤_点击开始更新`、`步骤_领取关闭弹窗`、`步骤_关闭右上角弹窗`、`步骤_点击屏幕开始`）→ `步骤_进入主界面点加号` → `步骤_点击兑换树苗` → `步骤_检查体力不足`（AP<40 时 StopApp 并返回 skipped）→ `步骤_点击加号箭头` → `步骤_点击交换` → `步骤_关闭成功提示` → `完成_关闭FGO`。任何节点超时都会落到 `失败_关闭FGO`。
- **通用弹窗处理**：「有就点掉、没有就跳过」，靠 `[JumpBack]` 挂在各节点 `next` 头部：
  - `步骤_领取关闭弹窗`：识别底部「关闭」按钮（模板 `gift_close.png` / `ok_btn.png` / `fp_close.png`），用于友情点数弹窗、礼物弹窗、兑换成功弹窗等；
  - `步骤_关闭右上角弹窗`：识别右上角「×」（`x_box_1.png` / `x_box_2.png` / `x_announce.png` / `x_tips.png`），用于公告、活动提示。
- **新增弹窗模板的方法**（弹窗不一定出现，没被识别时该步超时失败并会在 `runtime\debug\on_error\` 和 `runtime\debug\vision\` 留下截图）：
  1. 打开最新失败截图，裁下弹窗上的按钮（如「关闭」「×」），保存为 `resource/image/xxx.png`；
  2. 把文件名加到 `pipeline/fgo_apple.json` 对应节点的 `template` 数组，并在 `threshold` 数组追加阈值（一般 0.8~0.85）。
- 参数：`skip_low_ap`（自动跳过 / 直接判失败）、`package`（vivo 渠道服 `com.bilibili.fgo.vivo` / 官服 `com.bilibili.fatego`，运行时通过 `Resource.override_pipeline` 写进 `FGO_搓苹果`、`步骤_检查体力不足`、`完成_关闭FGO`、`失败_关闭FGO` 四个节点）、`entry`、`adb_path`、`address`、`timeout`。
- **官服适配说明**：模板图（关闭按钮、公告 ×、加号、树苗、交换等）截自 vivo 渠道服，官服游戏内 UI 基本一致；`步骤_关闭vivo弹窗`（`x_vivo.png`）在官服只是不会命中、无副作用。若官服启动时有不同的 B 站登录/公告/实名弹窗挡住画面，按 5.2 从 `on_error` 截图补一张按钮图即可。
- 调试现场：`modules/fgo_apple/runtime/debug/`（`vision/` 每次识别一张图、`on_error/` 失败全屏图、`maafw.log`）。**每次开跑前会自动清空上一轮的全部调试图片与 `maafw.log`**，只保留最近一轮现场，不会无限增长。

### 5.3 `ark_maa`
- 先清掉残留 `adb.exe`（避免和 MAA 自带的 adb 版本打架），再启动 `MAA.exe`。
- 按标题前缀 `MAA` 找主窗口 → 等窗口尺寸稳定并恢复显示 → **等 MAA 启动自检释放 `InterruptLock`**（读 `debug/gui.log` 出现 `InterruptLock: depth=0`，启动后约 7~10 秒；这期间点击会被 MAA 忽略）→ 按比例坐标点「Link Start!」。
- 点击后轮询 `gui.log`：18 秒仍无「开始任务」反应会重新置顶再点一次（最多 4 次）；确认开始后持续监控日志直到「任务已全部完成！」。
- 收尾：关闭 MAA 进程 → `adb shell am force-stop com.hypergryph.arknights` 强停方舟 → 清理 adb。
- 参数：`exe`、`dir`、`gui_log`、`package`、`adb_path`、`address`、`timeout`（默认 2400s）、`link_btn_x/y`（Link Start 按钮在窗口内的比例坐标）、`confirm_mode`（`等待全部任务完成` 正式用；`仅验证开始任务` 仅用于联调：MAA 一开始任务就收尾）。

### 5.4 `mumu_stop`
- `MuMuManager.exe control -v 1 shutdown` 并确认实例完全退出。参数：`manager`、`index`、`timeout`。

### 5.5 `endfield_launch`
- **必须**经鹰角启动器启动（直接运行 `Endfield.exe` 会白屏）：启动 `Launcher.exe` → 等标题为「鹰角启动器」的窗口 → 按比例坐标点右下角「开始游戏」→ 等 `Endfield.exe` 主窗口出现 → 等 `title_wait` 秒（Loading）→ 在标题画面点屏幕中心进入游戏（`title_click=是` 时，最多点 2 次）。
- 参数：`launcher`、`start_btn_x/y`、`title_wait`、`title_click`、`timeout`。

### 5.6 `maaend_run`
- 启动 `MaaEnd.exe`（STARTUPINFO 方式；它自己会 `runas` 提权，所以建议整个程序以管理员运行避免 UAC）→ 按面积 ≥150000 找真正的主窗口（启动瞬间有 22×22 的辅助小窗）→ 等 5 秒让界面初始化 → 置顶窗口 → 按比例坐标点底部「开始任务」。
- 监控 `<dir>/debug/` 下最新日志：出现任务提交/预任务记录视为已开始，持续等待直到出现 `tasks-completed`。
- 参数：`exe`、`dir`、`start_btn_x/y`（默认 0.601 / 0.951）、`timeout`（默认 7200s）、`confirm_mode`（同上；`仅验证开始任务` 用于「点中开始任务就结束」的快速验证）。

### 5.7 `cleanup`
- 按 `config.json → cleanup.kill` 中的进程名列表逐个结束并复查。参数：`kill`（逗号分隔的进程名列表）。

---

## 6. 目录结构

```
daily-auto/
├─ app.py                 PySide6 桌面端（步骤列表 / 参数表单 / 实时日志 / 开始停止）
├─ orchestrator.py        编排核心：按 flow.json 依次加载 modules/<id>/run.py；--events 输出 JSON 事件流给 GUI
├─ winutil.py             Win32 窗口枚举 / 置顶 / 恢复 / 真实鼠标点击（ctypes，无第三方依赖）
├─ config.json            各步骤参数（界面保存写回这里）
├─ flow.json              流程定义：default + flows{daily, selftest}
├─ requirements.txt       Python 依赖
├─ run_app.bat            直接启动 GUI
├─ run_all.bat            命令行无界面跑默认流程
├─ setup_task.bat / .ps1  管理员运行一次：注册最高权限计划任务 FGOAuto + 桌面快捷方式
├─ logs/                  每日运行日志（运行生成，不入库）
└─ modules/
   ├─ mumu_start/  mumu_stop/  endfield_launch/  ark_maa/  maaend_run/  cleanup/
   │    ├─ module.json    步骤名、说明、界面参数字段（key/label/type/options/default）
   │    └─ run.py         run(ctx) → ("done"|"skipped"|"failed", "摘要")，用 ctx.log/ctx.sleep/ctx.check_stop
   └─ fgo_apple/
        ├─ module.json
        ├─ run.py
        ├─ resource/image/*.png        模板图
        ├─ resource/pipeline/fgo_apple.json  MaaFramework 管线
        └─ runtime/                    运行产物（debug/日志/截图，运行生成，不入库）
```

想新增一个步骤：在 `modules/` 下新建文件夹，放 `module.json` + `run.py`，再到 `flow.json` 的 `daily.steps` 里加一行 `{ "id": "你的模块名", "enabled": true }` 即可，界面会自动出现。

---

## 7. 已知坑 / 注意事项

1. **ADB 冲突**：不要用 MuMu 的 `shell\adb.exe` 去起 adb server，会和 MAA 自带的 `adb.exe` 版本打架（MAA 连模拟器全部退出码 5）。`ark_maa` 启动前会先清掉残留 `adb.exe`；平时尽量别手动留 adb 进程。
2. **MAA 启动自检**：MAA 启动加载资源后有约 10 秒的 `InterruptLock: depth=1` 状态，期间所有点击被忽略且不记日志。`ark_maa` 已改为读 `gui.log` 等到 `depth=0` 再点，首次点击即命中。
3. **MAA / MaaEnd 窗口必须可见**：不能最小化（最小化时窗口 rect 为 -32000，会点空）；点击依赖真实鼠标事件，所以**运行期间不要动键盘鼠标**。
4. **MaaEnd 管理员权限**：`MaaEnd.exe` 自带 `runas` 提权，且预任务 `启动游戏（PC）` 需能创建子进程（不要放在沙箱/受限环境里跑）；用桌面快捷方式（计划任务、最高权限）启动可做到全程 0 次 UAC。
5. **终末地**：只能经 `Launcher.exe` → 「开始游戏」进入，直接起 `Endfield.exe` 白屏；启动后全屏独占、Loading 十几秒到几十秒，标题画面需点一下屏幕才进游戏。
6. **分辨率与缩放**：MuMu 必须 1920×1080；`endfield_launch` / `ark_maa` / `maaend_run` 的按钮坐标都是按窗口「比例」写的，针对 1920×1080、100% 显示缩放和默认窗口尺寸标定，改了窗口大小/DPI 缩放可能点偏（可在 `config.json` 改比例或 `start_btn_x/y`、`link_btn_x/y`）。
7. **调度器死锁坑（已修）**：从计划任务拉起的 GUI（`pythonw`）里用后台线程阻塞读 stdin 管道，同时主线程加载 numpy/OpenBLAS 的 DLL 会死锁。`orchestrator.py` 已改为 `PeekNamedPipe` 轮询读停止指令。
8. **FGO 截图 ROI**：`resource/pipeline/fgo_apple.json` 中所有 `roi` 必须在 1280×720 内（越界 maafw 会直接判定未命中）；改模板/ROI 时注意。
9. **FGO 官服/渠道服**：包名不同（官服 `com.bilibili.fatego`，vivo 渠道服 `com.bilibili.fgo.vivo`），`fgo_apple.package` 配置错会启动/关闭错应用或找不到游戏；pipeline 里的 `x_vivo.png` 弹窗模板只对 vivo 渠道服有效。
10. **弹窗种类多**：FGO 的活动/首次登录/友情点数等弹窗文案各不相同，通用思路是「只认按钮、不认文字」，没有匹配到的弹窗模板就按 5.2 的流程补一张按钮图。

---

## 8. 分享 / 分发

- **直接发压缩包**：把仓库内容打包成 `DailyAuto-v0.1.zip`（不含 `.venv/`、`logs/`、`modules/fgo_apple/runtime/`），对方解压后按「安装」一节操作即可；也可以把整个文件夹丢给对方的 AI，让它读本 README 帮忙安装并改 `config.json` 里的路径。
  - **官服（B 服）好友**：记得把 `config.json` → `fgo_apple.package` 改成 `com.bilibili.fatego`（vivo 渠道服保持默认的 `com.bilibili.fgo.vivo`）；
  - 压缩包里的模板图截自 vivo 渠道服，官服首次运行若遇到未识别的新弹窗，按 5.2 从 `modules/fgo_apple/runtime/debug/on_error/` 的最新截图补模板。
- **GitHub**：<https://github.com/WRF-DOT/daily-auto>

---

## 9. 更新记录

- **v0.1（2026-12-26）**：首个完整版本，真实全流程跑通（7 步共 2822s，耗时 47 分钟，无残留进程）。
  - FGO：补充友情点数弹窗的「关闭」按钮模板 `fp_close.png`（阈值 0.85，避免在行动力面板误触）；
  - 新增每次运行前自动清理 `runtime/debug/vision`、`runtime/debug/on_error` 与 `maafw.log` 的机制（此前单日累计 7200+ 张 / 约 540MB）；
  - 支持 FGO 官服（B 服）：`fgo_apple.package` 改为可配置，运行时覆盖 pipeline 的 StartApp/StopApp 包名（官服填 `com.bilibili.fatego`）；
  - 补齐 README、requirements.txt、.gitignore。

## 10. 许可证

未附开源许可证，默认保留所有权利；如需商用或二次分发请先联系作者。仅限个人学习与自用。

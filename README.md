# DailyAuto · 游戏日常一键助手 v0.4

Windows 桌面小工具（PySide6 图形界面）：点一下「开始执行」，按顺序自动完成三款游戏的每日任务，全程无需盯着。

```
流程：启动 MuMu → FGO 启动到主界面 →（FGO 搓苹果 / FGO 刷关卡 二选一）→ 明日方舟 + MAA → 关闭 MuMu → 启动终末地 → MAAEnd 全套日常 → 收尾清理
```

实测一整轮 **47 分钟 ~ 1 小时 45 分钟**（2026-12-26 实测 47 分钟，其中 MAA 约 13~18 分钟、MaaEnd 约 30~68 分钟；刷关卡流程另加 BBC 刷本次数，可能更久）。跑完后无残留进程。
本项目只包含「编排 + 点击 + 识别」的胶水代码，不包含游戏本体，也不包含 MAA / MaaEnd / BBchannel 本身。

> 仅供个人学习自用。使用自动化脚本存在账号风险，请自行评估。

---

## 1. 流程一览

界面只有一条「每日全套」流程（`flow.json` 的 `daily`）。FGO 的「搓苹果」和「刷关卡」都是步骤列表里的步骤，**互斥二选一**：默认勾选搓苹果，点勾刷关卡会自动取消搓苹果（反之亦然），选择会写回 `flow.json`，下次打开记住上次的选择。无界面 `run_all.bat` 也按保存的勾选跑。

步骤一览（3a / 3b 二选一）：

| # | 步骤 id | 做什么 | 成功判定 | 实测耗时 |
|---|---------|--------|----------|----------|
| 1 | `mumu_start` | 用 MuMuManager 启动 MuMu 实例 1，等 Android 启动完成、ADB 端口就绪 | `getprop sys.boot_completed=1` 且能 adb shell | 5~70s（冷启动更久） |
| 2 | `fgo_start` | 启动 FGO（官服/渠道服由包名决定）→ 关各类弹窗 → 停在前台主界面（**不关游戏**） | 走到节点 `到达主界面` | 60~85s |
| 3a | `fgo_apple`（默认勾选） | 从主界面开始：点体力加号 → 兑换青铜树苗 → 加号拉满 → 交换 → 关成功提示 → **关闭 FGO** | 走到 `完成_关闭FGO`；体力不足(AP<40)走 `步骤_检查体力不足` → 标记 **skipped** | 10~20s（不含启动） |
| 3b | `fgo_stage` | 从主界面开始：滑出「冠位戴冠战」→ 职阶页选剑士 → 关卡列表找目标关卡 → 点关卡 → 确认弹窗点「任务开始」→ 启动 BBchannel 并点「开始」→ 等「脚本停止！」弹窗 → **关闭 BBC 与 FGO** | 见 5.4 | 导航 ~30s + BBC 刷本（视配置的次数与等助战时间，可能很久） |
| 4 | `ark_maa` | 清残留 adb → 启动 MAA → 等窗口就绪且自检完成 → 点「Link Start!」→ 等全部任务完成 → 关 MAA、强停方舟 | MAA 日志出现「任务已全部完成！」 | 13~18 分钟 |
| 5 | `mumu_stop` | 关闭 MuMu 实例，为终末地让出屏幕/内存 | 实例完全退出 | ~5s |
| 6 | `endfield_launch` | 启动鹰角启动器 → 点右下角「开始游戏」→ 等终末地窗口 → 等 Loading → 标题画面点屏幕中心进入游戏 | 主窗口出现并点击完成 | ~90s |
| 7 | `maaend_run` | 启动 MaaEnd → 找主窗、等 5s 后置顶 → 点底部「开始任务」→ 等 16 个任务全部完成 | MaaEnd 日志出现 `tasks-completed` | 30~68 分钟 |
| 8 | `cleanup` | 结束 MaaEnd / go-service / cpp-algo / Endfield / Games / GamesPerf / PlatformProcess 残留进程 | 列表内进程全部不存在 | ~15s |

三个 FGO 步骤共用 `fgo_common/`（一套 MaaFramework pipeline 与模板图）与 `fgo_kit.py`（公共运行时）。

---

## 2. 环境要求

- **系统**：Windows 10 / 11 64 位（需要管理员权限完成首次初始化）
- **Python**：3.13（其他 3.10+ 理论上可用，未实测）
- **Python 依赖**：见 `requirements.txt`
- **模拟器**：MuMu 模拟器 12
  - 实例索引 **1**，分辨率 **1920×1080**（FGO 识别 pipeline 按长边 1280 缩放的 1280×720 画面制作）
  - ADB 端口：由 MuMu 自动分配（常见 16416，界面右上角「⚙ 设置」里可改）
- **游戏**（都需已登录、已有日常进度）：
  - FGO：**官服（B 服）** 包名 `com.bilibili.fatego`，或 **vivo 渠道服** 包名 `com.bilibili.fgo.vivo`
    - 在界面右上角「⚙ 设置」→「FGO」分组里填一次「FGO 游戏包名」，FGO 三个步骤自动共用（运行时会自动覆盖全部 StartApp/StopApp 节点，不用改 pipeline JSON）
  - 明日方舟（官服），包名 `com.hypergryph.arknights`
  - 终末地（通过鹰角启动器启动）
- **外部工具**（自行安装，路径在界面「⚙ 设置」里填）：
  - **MAA** v4.24.0：已在 MAA 里配好 MuMu 连接（「MuMu 模拟器 (16416) - 官服」）和要跑的日常任务队列
  - **MaaEnd** v3.2.0（自更新至 v3.7.0）：已配好 Win32-Front 截图方式与终末地「全套日常」预设；**需要管理员权限运行**
  - **BBchannel**（仅刷关卡流程）：装好 BBchannel 后把「BBC 程序路径」填成 `dist\BBchannel64\BBchannel.exe`（或 `启动.cmd`）；「BBC 工作目录」留空会自动从程序路径推导（手动填必须是 BBchannel 根目录，否则读不到 `scripts_settings.json`）；BBC 里预先配好要刷的关卡脚本、助战、次数（对应标签页 简中服）
  - 鹰角启动器：`Launcher.exe`

> 分配原则：**装机时配一次就好、对怎么打游戏没影响的东西**（MuMu / ADB / FGO 包名 / BBC / MAA / MaaEnd / 终末地路径、按钮比例、超时、收尾进程列表）统一放在 `config.json` 的 `common` 段，在界面右上角「⚙ 设置」页里改；**每次可能想换的玩法选项**（指定关卡、结束判定、体力不足时怎么办）留在对应步骤的右侧面板里。
> 全新安装的配置由 `config.example.json` 生成，路径 / FGO 包名默认都是空的（不含任何作者本机路径）。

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
- `run_all.bat`：无界面在命令行跑一遍当前默认流程（调试用）。

**首次配置**：第一次打开界面时会自动从 `config.example.json` 生成 `config.json`（路径全部为空）。点右上角「⚙ 设置」，填带「必填，还没填」占位字的项 —— MuMuManager / ADB 路径、FGO 游戏包名、MAA.exe、终末地启动器、MaaEnd.exe，要刷关卡再加 BBC 程序路径；`BBC 工作目录`、`gui.log 路径`、`MaaEnd 目录` 留空即可自动推导，不用管。也可以把本 README 和 `REFERENCE.md` 交给 AI，让它照本机实际安装位置帮你填 `config.json`。

---

## 4. 使用

图形界面分几块：

- **顶栏右侧「⚙ 设置」**：在**同一个窗口内**切到设置页（不另开窗口；右上角按钮变成「← 返回」），按分组统一配置公用参数 —— MuMu/ADB（路径、实例索引、ADB 端口）、FGO 包名、BBC 程序路径与工作目录、MAA（exe、gui.log、方舟包名、Link Start 按钮比例）、终末地启动器 / MAAEnd（路径、按钮比例、标题画面等待与自动点击）、各项超时、收尾要关闭的进程。保存写回 `config.json` 的 `common` 段，各步骤自动读取；有「恢复默认」按钮，运行中不能进设置页。
  - 路径 / 包名等默认留空：点「开始执行」时如果启用步骤缺必填项，会直接跳到设置页把缺的项标红并列出中文名，不会白跑；手动点「保存并返回」时若必填还空着也会先列清单确认。
  - `BBC 工作目录`、`gui.log 路径`、`MaaEnd 目录` 留空时自动从对应的 exe 路径推导（推导规则见 `REFERENCE.md`）。
- **左侧步骤列表**：显示每一步状态徽标（待执行 / 执行中 / 完成 / 跳过 / 失败）。每步前面的勾选框控制是否启用；**「FGO 每日搓苹果」与「FGO 刷关卡（BBC）」互斥**（勾上一个自动取消另一个），选择即时写回 `flow.json`，下次打开记住上次的选择。默认勾选搓苹果。全选时 FGO 两项仍保持搓苹果。
- **右侧上方**：选中步骤的说明与参数表单，改动即时写回 `config.json`。`fgo_stage` 的「指定关卡」是一个下拉框，选项来自 `fgo_common/stages.json`。
- **右侧下方 + 底部**：实时日志、状态与「开始执行 / 停止」按钮。停止会立刻中断当前步骤（FGO 会顺带关闭游戏收尾；BBC 等待中也会关掉 BBC 与 FGO）。
- 双击启动后窗口会先置顶约 1 秒再取消置顶，不会缩在别的窗口后面让人以为没打开；已有实例在跑时再次启动会把原窗口带到前台。

命令行也可以直接跑：

```bat
.venv\Scripts\python.exe orchestrator.py                      :: 跑默认流程（daily，按 flow.json 里保存的勾选）
.venv\Scripts\python.exe orchestrator.py --flow daily          :: 同上（勾了刷关卡就跑刷关卡）
.venv\Scripts\python.exe orchestrator.py --flow selftest       :: 只跑收尾
.venv\Scripts\python.exe orchestrator.py --list                :: 列出所有流程与步骤
```

每次运行的日志会追加保存在 `logs\YYYY-MM-DD.log`（含每步耗时、经过节点、失败原因）。

---

## 5. 各步骤细节

### 5.1 `mumu_start`
- 用 `MuMuManager.exe info -v 1` / `control -v 1 launch` 启动实例，轮询 Android `sys.boot_completed` 与 ADB 端口。
- 若残留的 `MuMuNxMain.exe` 导致 launch 返回 0 但实例没起来，会自动杀掉残留进程重新 launch（25s 未起来才触发）。
- 参数全部来自「⚙ 设置」（`manager` / `index` / `port` / `timeout`），步骤面板里无需改动。

### 5.2 FGO 公共部分：`fgo_common/` + `fgo_kit.py` + `fgo_start`
- 资源统一在 `fgo_common/resource/`：
  - `image/`：模板图（FGO 弹窗/按钮 + 关卡导航模板）
  - `pipeline/`：`common.json`（通用弹窗处理 + `失败_关闭FGO`）、`start.json`（启动到主界面）、`apple.json`（搓苹果）、`stage_saber.json`（剑冠位战导航）
- `fgo_kit.py`：
  - `FgoSession.connect()`：初始化 maafw → 加载 `fgo_common/resource` bundle → 自动扫描全部 `StartApp` / `StopApp` 节点按 `package` 覆盖包名 → 连接 ADB（含重试与截图校验）；
  - `FgoSession.run(entry)`：执行 pipeline 入口节点，支持中途停止（中断任务并关闭 FGO）；
  - `FgoSession.close_app()`：`am force-stop` 关游戏（走同一个 controller，不另起 adb）；
  - `clean_debug()`：每次运行前清空 `runtime/debug/vision`、`runtime/debug/on_error`、`maafw.log`；
  - `load_stages()` / `stage_by_name()`：读取 `fgo_common/stages.json` 关卡注册表。
- **`fgo_start`**（`modules/fgo_start/`）：入口 `FGO_启动`（StartApp）→ 若干 `[JumpBack]` 弹窗处理器（`步骤_引导点击`、`步骤_关闭vivo弹窗`、`步骤_点击开始更新`、`步骤_领取关闭弹窗`、`步骤_关闭右上角弹窗`、`步骤_点击屏幕开始`）→ `到达主界面`（识别左下角体力加号 `ap_plus.png`，ROI `[125,652,95,66]`）。成功即停，**不关游戏**；超时落到 `失败_关闭FGO`。`package` / `adb_path` / `address` 来自「⚙ 设置」，`entry` 为内部字段不对外显示。

### 5.3 `fgo_apple`（搓苹果）
- 入口是 `步骤_进入主界面入口`（假设已在前台主界面，由 `fgo_start` 负责；单独启用本步而没跑 `fgo_start` 会超时失败）：用 5 个模板（`ap_plus` + 4 个右上角 ×）全屏识别，遇到跨日「游戏公告」等弹窗会先走 `[JumpBack]步骤_关闭右上角弹窗` 点掉，再进入 `步骤_进入主界面点加号`。
- 主干：`步骤_进入主界面点加号` → `步骤_点击兑换树苗` → `步骤_检查体力不足`（AP<40 时 StopApp 并返回 skipped）→ `步骤_点击加号箭头` → `步骤_点击交换` → `步骤_关闭成功提示` → `完成_关闭FGO`。任何节点超时都会落到 `失败_关闭FGO`。
- **判定顺序很重要**：各节点 `next` 里「正向节点」排在 `[JumpBack]` 弹窗处理器**前面**。否则 `fp_close.png`（白底圆角「关闭」按钮）会先匹配到「行动力回复」面板自带的「关闭」而把面板关掉，陷入 点加号→面板开了又关 的死循环（实测踩过；另有朋友在旧版踩到 `领取关闭弹窗` 排最前的同款坑，已修复）。同时 `fp_close` 的阈值从 0.85 提到 **0.9**（实测真弹窗 0.99+，行动力面板约 0.81~0.90）。
- **通用弹窗处理**：「有就点掉、没有就跳过」，靠 `[JumpBack]` 挂在各节点 `next`：
  - `步骤_领取关闭弹窗`：识别底部「关闭」按钮（`gift_close.png` / `ok_btn.png` / `fp_close.png`，阈值 0.8 / 0.8 / 0.9），用于友情点数弹窗、礼物弹窗、兑换成功提示等；
  - `步骤_关闭右上角弹窗`：识别右上角「×」（`x_box_1.png` / `x_box_2.png` / `x_announce.png` / `x_tips.png`），用于公告、活动提示。
- 参数：`skip_low_ap`（自动跳过 / 直接判失败）留在步骤面板；`entry`（默认 `步骤_进入主界面入口`，会先顺手点掉跨日公告等弹窗再进主流程）为内部字段不显示；`package` / `adb_path` / `address` 来自「⚙ 设置」。
- **新增弹窗模板的方法**：打开最新失败截图（`modules/<步骤>/runtime/debug/on_error/` 或 `vision/`），裁下按钮存为 `fgo_common/resource/image/xxx.png`，把文件名加到对应节点 `template` 数组并在 `threshold` 追加阈值（一般 0.8~0.85）。
- **模板选取原则（尤其画面里有重复文字时）**：
  1. **别把多处共用的文字裁进去**：标题、共用前缀（如职阶页顶部的「冠位戴冠战」、关卡行的「冠位钻研战〔…〕」）会让所有同类项都拿高分，导致误判「已选中/已找到」。模板只裁**该目标独有**的部分（选中卡片里的两行字、难度后缀 + 右侧「推荐等级★★★」）。
  2. **ROI 收紧到目标唯一出现的槽位**：只在目标会出现的位置识别（如选中卡片槽位 `[120,318,310,100]`），避开相邻行/其他卡片，不靠全屏搜索。
  3. **大块、动态背景的模板要缩小**：整块按钮/整行带动态水纹、光效时匹配分跳变（水 VII 整块实测只有 0.77~0.84），裁成紧凑的「文字后缀 + 星级」（237×26）后实跑帧 0.91~0.95；不要用二值化/掩码去硬救。
  4. **用反例验分**：在「非目标页面/非目标行」上也测同一模板，确认分数与阈值有足够间隔（如剑士模板在额外职阶页 0.31、目标页 0.998；水 VII 非目标行 ≤0.76）。阈值不够就换区域/改裁切，而不是硬抬阈值。

### 5.4 `fgo_stage`（刷关卡 + BBchannel）
- **指定关卡**：下拉框读自 `fgo_common/stages.json` 的 `stages[].name`，每条记录包含：
  ```json
  { "id": "saber_grand_duel", "name": "剑冠位战",
    "desc": "…说明…", "entry": "步骤_主界面_开始",
    "confirm_node": "步骤_关卡确认弹窗", "goal_node": "完成_进入关卡",
    "ok_texts": ["已完成", "疑似缺少关卡刷本所需道具"],
    "overrides": { "步骤_职阶_判断目标": {"template": "class_saber_text.png"}, "…": {} } }
  ```
  `overrides` 以 pipeline 节点名为键，按关卡覆盖节点的 `template` / `threshold` 等字段（运行时作为 `pipeline_override` 传给 maafw），所以两关卡共用同一套节点、只换模板图。
  当前两条：「剑冠位战」（`saber_grand_duel`：主界面滑出「冠位戴冠战」横幅 → 职阶页选剑士 → 关卡列表找「冠位钻研战〔剑士〕VI」→ 点关卡）与「额外职阶II」（`extra2_grand_duel`：职阶列表向上切到额外职阶 II → 列表上滑找最高难度「水 VII」→ 点关卡）。
- **pipeline 节点**（`fgo_common/resource/pipeline/stage_saber.json`，坐标均为 1280×720）：
  1. `步骤_主界面_开始`（5 模板全屏识别：主界面体力加号 + 4 个右上角 ×；遇到跨日「游戏公告」等弹窗先 `[JumpBack]步骤_关闭右上角弹窗` 点掉）→ 有横幅就点（`步骤_寻找冠位戴冠战横幅`），没有就上滑（`步骤_主界面_滑动找横幅`，最多 6 次）直到横幅出现；
  2. `步骤_职阶_判断目标`（在**选中卡片槽位**的窄 ROI `[120,318,310,100]` 里只识别选中卡两行文字——不含所有职阶共用的标题「冠位戴冠战」，也不包含上下相邻的暗色卡片行；模板按关卡覆盖：剑士用 `class_saber_text.png`（剑士 + Grand Duel [Saber]），额外职阶 II 用 `class_extra2_text.png`；命中后**等 `pre_delay` 2.8s 过场动画**再点「挑战」固定坐标）；没选中就 `步骤_职阶_点向上箭头`（自循环，每次 0.9s，最多 18 次；列表会循环，目标职阶总能点到）；
  3. `步骤_关卡列表_点击关卡`（识别当前关卡的最高难度行：剑士 `quest_name_saber.png`（后缀+推荐等级★，不含共用前缀「冠位钻研战〔剑士〕」），额外职阶 II `extra2_water_vii.png`；阈值 0.88 确保完整露出才点）→ 接 `步骤_关卡确认弹窗` 或 `步骤_道具不足提示`；
  4. `步骤_关卡列表_滑动找关卡`（上滑找后续关卡，自循环最多 8 次；模板为列表标题锚点 `list_saber_title.png` / `list_extra2_title.png`，阈值 0.88，表示「在关卡列表页但目标行还没露出来」）；
  5. `步骤_关卡列表_底部回拉`（滑到底只剩「冠位认定战」时的手指下拉回拉，最多 3 次；模板 `saber_kaisutei_title.png` / `extra2_kaisutei_title.png`，阈值 0.9 / 0.88）；
  6. `步骤_关卡确认弹窗`（识别「取消」按钮 `btn_cancel.png`，AP 够不够都存在）→ `步骤_点击任务开始`（识别「任务开始」按钮 `btn_quest_start.png`；AP<40 时这里会变成「回复AP」按钮，匹配不到 → 超时失败）；**「仅验证选关」模式会把该节点 `next` 覆盖为空，走到确认弹窗就结束（不耗体力、不点任务开始）**；
  7. `步骤_道具不足提示`（识别「挑战该任务所需 风暴罐 不足」弹窗的关闭按钮 `btn_close_ok.png`）：点中了目标行但风暴罐/白纸不足时出现；`仅验证选关` 模式下算成功（说明选关链路正确），BBC 模式算失败；
  8. `完成_进入关卡`：识别右上角「助战选择」标题 `support_title.png`。
- **BBC 阶段**（`modules/fgo_stage/run.py`）：
  1. 若有残留 `BBchannel.exe` 先结束；`Popen(bbc_exe, cwd=bbc_cwd)` 启动（支持 exe 或 `.cmd`）；
  2. 按 pid 找窗口：BBC 主窗口可能比「免责声明！」(#32770) 先出现，所以主窗出现后还会继续观察 2.5s，发现免责声明就点「确定」（鼠标点不到时改发 `BM_CLICK`）；**不点免责声明的确定，BBC 不会响应「开始」**。若出现其他 `#32770` 异常弹窗（如自动连接失败）直接报错退出；
  3. `_ensure_onscreen`：BBC 会记住上次窗口位置，可能跑到 2560×1600@150% 屏幕外，先挪回屏幕内；再置顶（不用会点标题栏兜底的 `winutil.activate`，鼠标被 MuMu 锁住时会误点游戏）→ 截窗口图 NCC 匹配 `assets/bbc_start_btn.png` 找圆形「开始」按钮（失败退回窗口比例 0.487, 0.887）→ 点击（`_safe_click`：`SetCursorPos` 失效时改给窗口 `PostMessage` 鼠标消息）→ 对比点击前后窗口截图 diff，没变化就换方式重试；
  4. **等待完成**：每 5s 只 `EnumWindows` 查是否有标题含「脚本停止」的对话框（不截图），每 60s 打一条进度日志；命中后读取弹窗正文，含 `stages.json` 里 `ok_texts` 任意片段即算成功（默认含「已完成」；剑冠位战另有「疑似缺少关卡刷本所需道具」—— 冠位战靠道具/次数，次数耗尽时 BBC 就弹这句，属正常收尾；`用户退出` 等算失败）；超时默认 3 小时；BBC 进程/窗口提前消失也会判失败；
  5. 收尾：`taskkill /F /T` 关 BBC → 用 maafw controller `am force-stop` 关 FGO。失败或用户停止时同样会关 BBC 与 FGO。
- 参数：步骤面板只留 `stage`（指定关卡下拉框）和 `confirm_mode`（`等待 BBC 完成` / `仅验证选关`）；`bbc_exe` / `bbc_cwd` / `timeout`（等待 BBC 完成超时，秒）、`package` / `adb_path` / `address` 都在「⚙ 设置」里。
- **以后新增关卡**：完整步骤见 **§10「新增关卡指南」**（照着做即可；也可以把 §10 整节发给 AI，让它按本机截图帮你加）。
- **实测记录**：2026-12-27 00:39–00:46 完整跑通 `fgo_start → fgo_stage`（剑冠位战：导航 19.5s + BBC 340s，终态弹窗「页面0任务结束！／疑似缺少关卡刷本所需道具，如白纸本次数等。」判 done），BBC 与 FGO 均已关闭。
- **两关卡选关实测（仅验证选关，2026-12-27 02:59 / 03:01）**：`fgo_start` 到主界面后依次跑通——剑冠位战（17.1s，`步骤_职阶_判断目标 → 步骤_关卡列表_点击关卡 → 步骤_道具不足提示`，进入列表即看到剑士 VI 无需滑动）；额外职阶 II（26.1s，`步骤_职阶_点向上箭头 ×2 → 步骤_职阶_判断目标 → 步骤_关卡列表_滑动找关卡 ×3 → 步骤_关卡列表_点击关卡 → 步骤_道具不足提示`，三次上滑后命中水 VII，未滑到底故 `步骤_关卡列表_底部回拉` 未触发，其模板已在底部截图离线验证 1.0）。**跑之前必须确认游戏真的在主界面**（`fgo_start` 或手动回主界面并关掉公告）；如果停在冠位戴冠战职阶页/关卡列表页，`步骤_主界面_开始` 仍会匹配到 ap_plus 然后一直滑横幅直到超时。

### 5.5 `ark_maa`
- 先清掉残留 `adb.exe`（避免和 MAA 自带的 adb 版本打架），再启动 `MAA.exe`。
- 按标题前缀 `MAA` 找主窗口 → 等窗口尺寸稳定并恢复显示 → **等 MAA 启动自检释放 `InterruptLock`**（读 `debug/gui.log` 出现 `InterruptLock: depth=0`，启动后约 7~10 秒；这期间点击会被 MAA 忽略）→ 按比例坐标点「Link Start!」。
- 点击后轮询 `gui.log`：18 秒仍无「开始任务」反应会重新置顶再点一次（最多 4 次）；确认开始后持续监控日志直到「任务已全部完成！」。
- 收尾：关闭 MAA 进程 → `adb shell am force-stop com.hypergryph.arknights` 强停方舟 → 清理 adb。
- 参数：步骤面板只留 `confirm_mode`（`等待全部任务完成` 正式用；`仅验证开始任务` 仅用于联调）；`exe`、`gui_log`、`package`（方舟包名 `ark_package`）、`adb_path`、`address`、`timeout`（默认 2400s）、`link_btn_x/y`（Link Start 按钮比例）都在「⚙ 设置」里。

### 5.6 `mumu_stop`
- `MuMuManager.exe control -v 1 shutdown` 并确认实例完全退出。参数（`manager` / `index` / `timeout`）都来自「⚙ 设置」。

### 5.7 `endfield_launch`
- **必须**经鹰角启动器启动（直接运行 `Endfield.exe` 会白屏）：启动 `Launcher.exe` → 等标题为「鹰角启动器」的窗口 → 按比例坐标点右下角「开始游戏」→ 等 `Endfield.exe` 主窗口出现 → 等 `title_wait` 秒（Loading）→ 在标题画面点屏幕中心进入游戏（`title_click=是` 时，最多点 2 次）。
- 参数全部来自「⚙ 设置」（`launcher` / `start_btn_x/y` / `title_wait` / `title_click` / `timeout`）。

### 5.8 `maaend_run`
- 启动 `MaaEnd.exe`（STARTUPINFO 方式；它自己会 `runas` 提权，所以建议整个程序以管理员运行避免 UAC）→ 按面积 ≥150000 找真正的主窗口（启动瞬间有 22×22 的辅助小窗）→ 等 5 秒让界面初始化 → 置顶窗口 → 按比例坐标点底部「开始任务」。
- 监控 `<dir>/debug/` 下最新日志：出现任务提交/预任务记录视为已开始，持续等待直到出现 `tasks-completed`。
- 参数：步骤面板只留 `confirm_mode`（同上；`仅验证开始任务` 用于「点中开始任务就结束」的快速验证）；`exe`、`dir`、`start_btn_x/y`（0.601 / 0.951）、`timeout`（7200s）都在「⚙ 设置」里。

### 5.9 `cleanup`
- 按「⚙ 设置」→「收尾要关闭的进程」（`cleanup_kill`，英文逗号分隔）逐个结束并复查。

---

## 6. 目录结构

```
daily-auto/
├─ app.py                 PySide6 桌面端（主界面 / 窗口内设置页 / 步骤列表互斥勾选 / 参数表单 / 实时日志 / 开始停止 / 启动置顶）
├─ orchestrator.py        编排核心：按 flow.json 依次加载 modules/<id>/run.py；--events 输出 JSON 事件流给 GUI
├─ common_config.py       公用设置唯一声明 FIELDS（28 项：分组/中文名/默认值/必填/留空推导/提示）+ load_common / resolve / required_missing / ensure_config_file
├─ winutil.py             Win32 窗口枚举 / 置顶 / 恢复 / 真实鼠标点击（ctypes，无第三方依赖）
├─ fgo_kit.py             FGO 公共运行时（FgoSession、关卡注册表与节点引用校验、包名覆盖、清理调试缓存）
├─ fgo_common/
│  ├─ stages.json         刷关卡注册表（GUI「指定关卡」下拉框的数据源）
│  └─ resource/
│     ├─ image/*.png      全部 FGO 模板图（弹窗按钮 + 关卡导航）
│     └─ pipeline/        common.json / start.json / apple.json / stage_saber.json
├─ config.json            个人配置（不入库；首次启动由 config.example.json 自动生成）：common 段 + 各步骤玩法选项
├─ config.example.json    配置模板：路径 / FGO 包名留空，其余填通用默认值
├─ REFERENCE.md           参考手册：common / 步骤 / stages / module / flow 字段表、pipeline 节点表、各文件方法名表
├─ flow.json              流程定义：default=daily + 步骤勾选状态（含互斥 FGO 项与上次选择）
├─ requirements.txt       Python 依赖
├─ run_app.bat            直接启动 GUI
├─ run_all.bat            命令行无界面跑默认流程
├─ setup_task.bat / .ps1  管理员运行一次：注册最高权限计划任务 FGOAuto + 桌面快捷方式
├─ logs/                  每日运行日志（运行生成，不入库）
└─ modules/
   ├─ mumu_start/  mumu_stop/  endfield_launch/  ark_maa/  maaend_run/  cleanup/
   │    ├─ module.json    步骤名、说明、界面参数字段（key/label/type/options/options_file/default；shared 映射 common，hidden 为内部字段）
   │    └─ run.py         run(ctx) → ("done"|"skipped"|"failed", "摘要")，用 ctx.log/ctx.sleep/ctx.check_stop
   ├─ fgo_start/          module.json + run.py（启动到主界面）
   ├─ fgo_apple/          module.json + run.py（搓苹果）
   └─ fgo_stage/          module.json + run.py（刷关卡 + BBC）+ assets/bbc_start_btn.png + runtime/
```

想新增一个步骤：在 `modules/` 下新建文件夹，放 `module.json` + `run.py`，再到 `flow.json` 需要它的 `steps` 里加一行 `{ "id": "你的模块名", "enabled": true }` 即可，界面会自动出现。
字段类型 `select` 支持写死 `options`，也支持 `options_file`（如 `fgo_common/stages.json`，取每项的 `name`）。
字段总表、`stages.json` 字段说明、pipeline 节点表、各文件的方法名表都整理在 **`REFERENCE.md`**。

---

## 7. 已知坑 / 注意事项

1. **ADB 冲突**：不要用 MuMu 的 `shell\adb.exe` 去起 adb server，会和 MAA 自带的 `adb.exe` 版本打架（MAA 连模拟器全部退出码 5）。`ark_maa` 启动前会先清掉残留 `adb.exe`；平时尽量别手动留 adb 进程。
2. **MAA 启动自检**：MAA 启动加载资源后有约 10 秒的 `InterruptLock: depth=1` 状态，期间所有点击被忽略且不记日志。`ark_maa` 已改为读 `gui.log` 等到 `depth=0` 再点，首次点击即命中。
3. **MAA / MaaEnd / BBC 窗口必须可见**：不能最小化（最小化时窗口 rect 为 -32000，会点空）；点击依赖真实鼠标事件，所以**运行期间不要动键盘鼠标**。
4. **MaaEnd 管理员权限**：`MaaEnd.exe` 自带 `runas` 提权，且预任务 `启动游戏（PC）` 需能创建子进程（不要放在沙箱/受限环境里跑）；用桌面快捷方式（计划任务、最高权限）启动可做到全程 0 次 UAC。
5. **终末地**：只能经 `Launcher.exe` → 「开始游戏」进入，直接起 `Endfield.exe` 白屏；启动后全屏独占、Loading 十几秒到几十秒，标题画面需点一下屏幕才进游戏。
6. **分辨率与缩放**：MuMu 必须 1920×1080；`endfield_launch` / `ark_maa` / `maaend_run` 的按钮坐标都是按窗口「比例」写的，针对 1920×1080、100% 显示缩放和默认窗口尺寸标定，改了窗口大小/DPI 缩放可能点偏（可在 `config.json` 改比例或 `start_btn_x/y`、`link_btn_x/y`）；BBC 的开始按钮优先用窗口截图做模板匹配，不依赖固定比例。
7. **调度器死锁坑（已修）**：从计划任务拉起的 GUI（`pythonw`）里用后台线程阻塞读 stdin 管道，同时主线程加载 numpy/OpenBLAS 的 DLL 会死锁。`orchestrator.py` 已改为 `PeekNamedPipe` 轮询读停止指令。
8. **FGO 截图 ROI**：所有 pipeline 的 `roi` 必须在 1280×720 内（越界 maafw 会直接判定未命中）；关卡模板图也是从 1920×1080 截图缩放到 1280 比例裁剪的。
9. **FGO 官服/渠道服**：包名不同（官服 `com.bilibili.fatego`，vivo 渠道服 `com.bilibili.fgo.vivo`），`fgo_start/fgo_apple/fgo_stage` 三处 `package` 要填一致；`x_vivo.png` 弹窗模板只对 vivo 渠道服有效。
10. **FGO 过渡动画期间点击无效**：点横幅进职阶页有约 3s 的入场动画，期间点「挑战」会被吞掉（日志显示 Action 成功但页面没变）。`步骤_职阶_判断目标` 已加 `pre_delay: 2800`；如果以后新增关卡也有类似过场，记得加 `pre_delay`。
11. **刷关卡需要 AP ≥ 40**：AP 不足时确认弹窗的按钮会变成「回复AP」而不是「任务开始」，`步骤_点击任务开始` 匹配不到会超时失败（不会误点成回复 AP）。
12. **fgo_apple 的弹窗判定顺序**：`next` 里正向节点必须排在 `[JumpBack]` 弹窗处理器前面，否则 `fp_close.png` 会把「行动力回复」面板的关闭按钮当成弹窗点掉（见 5.3）。
13. **等 BBC 完成**：`fgo_stage` 每一步只查窗口标题，不截图；但等助战/打多把本身可能很久，超时默认 10800s，可按需要改 `timeout`。BBC 弹窗正文含 `stages.json` 的 `ok_texts`（默认「已完成」，剑冠位战另加「疑似缺少关卡刷本所需道具」）才算成功；「用户退出」等算失败（多半是 BBC 自己的设置/脚本问题）。
14. **弹窗种类多**：FGO 的活动/首次登录/友情点数等弹窗文案各不相同，通用思路是「只认按钮、不认文字」，没有匹配到的弹窗模板按 5.3 的流程补一张按钮图。跨日（0 点后）登录会蹦「游戏公告」挡住主界面，`fgo_start`/`fgo_apple`/`fgo_stage` 的入口都带 `[JumpBack]步骤_关闭右上角弹窗` 处理。
15. **MuMu 在前台会锁鼠标**：窗口化/前台 MuMu 捕获鼠标时 `SetCursorPos` 返回 0、光标不动，`mouse_event` 会点到别处。对 BBC 的点击统一走 `_safe_click`（检测光标没到位就 `PostMessage` 鼠标消息）/ `BM_CLICK`，不要用 `winutil.activate` 的点击兜底。
16. **BBC 免责声明时序**：主窗口比免责声明弹窗先出现；不点确定，点「开始」不会真正开刷。代码已处理（主窗出现后观察 2.5s 持续点确定）。
17. **运行期间别动鼠标键盘**：所有点击依赖真实鼠标（MuMu 窗口化 + 鼠标被占/被移动都可能点偏）。
18. **跑 `fgo_stage` 前必须在主界面**：`步骤_主界面_开始` 靠左下角 `ap_plus` 判定「在主界面」，但冠位戴冠战职阶页 / 关卡列表页也可能匹配到它，错页后会在 `步骤_主界面_滑动找横幅` 一直滑到超时。正式流程里 `fgo_start` 保证到主界面；手测时别只点返回，要先确认回到主界面（可看公告是否挡住）。

---

## 8. 分享 / 分发

- **直接发压缩包**：把仓库内容打包（不含 `.venv/`、`logs/`、`modules/*/runtime/`、`config.json`），对方解压后按「安装」一节操作即可；也可以把整个文件夹丢给对方的 AI，让它读本 README 和 `REFERENCE.md` 帮忙安装并照本机实际路径填 `config.json`（首次启动会自动从 `config.example.json` 生成空白配置）。
  - **FGO 包名**：首次配置时按自己的服务器填 —— 官服（B 服）`com.bilibili.fatego`，vivo 渠道服 `com.bilibili.fgo.vivo`（FGO 三个步骤共用）；
  - 刷关卡流程还需对方自行安装 BBchannel 并在设置页填「BBC 程序路径」（`bbc_cwd` 留空自动推导）、在 BBC 里配好脚本；
  - 压缩包里的模板图截自 vivo 渠道服，官服首次运行若遇到未识别的新弹窗，按 5.3 从 `modules/<步骤>/runtime/debug/on_error/` 的最新截图补模板。
- **GitHub**：<https://github.com/WRF-DOT/daily-auto>

---

## 9. 更新记录

- **v0.4（2026-12-27）**：最终版（功能冻结）。
  - 新增 §10「新增关卡指南」：完整写出模板裁切、坐标换算、`stages.json` 字段、节点字段速查、校验命令、仅验证选关测试与失败速查，照做或把该节交给 AI 即可扩展新关卡；
  - `fgo_start` / `fgo_apple` 失败自动重试一次（`fgo_apple` 失败会重跑 `fgo_start → fgo_apple`），应付公告、弹窗类一次性干扰；
  - 版本号升至 v0.4，作为功能冻结的最终版本。
- **v0.3（2026-12-27）**：设置页改为窗口内跳转；所有装机参数（BBC / MAA / MAAEnd / 终末地 / MAA 路径、按钮比例、超时、收尾进程）从步骤面板移进设置页，步骤面板只留关卡选择、结束判定、体力不足时等玩法选项；共享字段扩展为 `shared` 直接映射 `common` 键。
  - （同日补充，不另升版本号）配置默认值不再包含作者本机路径：`config.example.json` 路径 / FGO 包名留空，`config.json` 加入 `.gitignore` 并在首次运行时自动复制生成；`common_config.py` 把 `DEFAULTS` + `GROUPS` + `SELECT_OPTIONS` 合并为单一 `FIELDS` 声明（28 项含分组 / 中文名 / 默认 / 必填 / 留空推导 / 提示），`module.json` 的 shared 字段不再重复写 `default`；运行前校验必填设置，缺失时 GUI 自动跳到设置页标红并拦截（无界面运行也会直接报出缺哪项），保存时必填为空先列清单确认；`bbc_cwd` / `maa_gui_log` / `maaend_dir` 留空时从对应 exe 路径自动推导；`fgo_stage` 启动时校验 `stages.json` 引用的节点是否存在；新增 `REFERENCE.md`（字段表 + pipeline 节点表 + 方法名表）。
  - （同日补充，不另升版本号）`fgo_stage` 选关改版：`stages.json` 增加 `overrides`（按关卡覆盖节点模板/阈值），新增第二关卡「额外职阶II」（`extra2_grand_duel`，最高难度水 VII）；职阶判断节点改名 `步骤_职阶_判断目标`，模板改为只含选中卡片两行文字的 `class_saber_text.png` / `class_extra2_text.png`（不再误含共用标题行）；关卡列表新增 `步骤_关卡列表_滑动找关卡`（上滑找目标行）、`步骤_关卡列表_底部回拉`（滑到底只剩「冠位认定战」时下拉回拉）、`步骤_道具不足提示`（风暴罐/白纸不足弹窗，仅验证选关算通过）；删除旧 `步骤_关卡列表_下拉` 与 `quest_name_extra2.png`；`missing_stage_nodes` 扩展校验 `overrides` 节点名与模板文件；两关卡仅验证选关真机跑通（17.1s / 26.1s）。
  - （同日补充，不另升版本号）分发前清理：移除未使用的 OCR 模型 `fgo_common/resource/model/ocr/`（约 30MB；26 个节点全是模板匹配，无 OCR 调用，压缩包由 27MB 降到约 1MB）；GUI 子进程输出/错误改用增量 UTF-8 解码（避免汉字跨管道块变 `�`）；`StopRequested` 异常类移到 `fgo_kit.py` 由 `fgo_kit` 与 `orchestrator` 共用（不再按类名字符串判断）；清理 `_stdin_watcher` 不可达的非 Windows 分支、`Orchestrator._human_out` 无用赋值；`Ctx.wait_until` 超时会带上条件函数最近一次异常原因。
  - （同日补充，不另升版本号）`fgo_start` / `fgo_apple` 失败自动重试：编排器对这两步各给 1 次重试机会——`fgo_start` 失败就重跑 `fgo_start`；`fgo_apple` 失败则重跑 `fgo_start → fgo_apple`（搓苹果失败时模块已关掉 FGO，需重新启动）；重试仍失败才按原逻辑判失败并停止流程。
- **v0.2（2026-12-27）**：FGO 拆出独立步骤 + 刷关卡 + 设置与交互改进
  - 拆分为 `fgo_start`（启动到主界面）/ `fgo_apple`（搓苹果）/ `fgo_stage`（刷关卡 + BBC），公共代码抽到 `fgo_kit.py`、资源移到 `fgo_common/`；
  - 包名覆盖改为自动扫描全部 `StartApp`/`StopApp` 节点；
  - 新增 `fgo_stage` 模块：关卡下拉框（`fgo_common/stages.json`，当前「剑冠位战」）、关卡导航 pipeline、BBC 启动/点开始/等「脚本停止！」/收尾、`仅验证选关` 联调模式；剑冠位战 `ok_texts` 加入「疑似缺少关卡刷本所需道具」（次数耗尽属正常收尾）；真机全流程跑通（导航 19.5s + BBC 340s）；
  - BBC 稳定性修复：免责声明时序（主窗先出现也要点确定）、`BM_CLICK` 兜底、窗口超出屏幕时挪回（`_ensure_onscreen`）、`_safe_click` 在 MuMu 锁鼠标时改投递窗口消息、点「开始」后对比窗口截图确认；
  - 跨日「游戏公告」弹窗：`fgo_stage`/`fgo_apple` 入口（`步骤_进入主界面入口`）改为多模板全屏识别 + `[JumpBack]步骤_关闭右上角弹窗`；
  - 修复 `fgo_apple` 中 `fp_close.png` 误关行动力面板导致死循环的问题（正向节点排到 `[JumpBack]` 前面，`fp_close` 阈值 0.85 → 0.9）；
  - GUI 改版：去掉右上角流程下拉，搓苹果 / 刷关卡作为步骤在列表中互斥勾选（默认搓苹果，记忆上次选择写回 `flow.json`）；新增「⚙ 设置」（**v0.3：改为窗口内页面跳转，不另开窗口**）把路径 / 包名 / 端口 / 按钮比例 / 超时全部收到 `config.json` 的 `common` 段，步骤面板只留玩法选项（关卡、结束判定、体力不足时）；启动时窗口先置顶约 1 秒。
- **v0.1（2026-12-26）**：首个完整版本，真实全流程跑通（7 步共 2822s，耗时 47 分钟，无残留进程）。
  - FGO：补充友情点数弹窗的「关闭」按钮模板 `fp_close.png`（阈值 0.85，避免在行动力面板误触）；
  - 新增每次运行前自动清理 `runtime/debug/vision`、`runtime/debug/on_error` 与 `maafw.log` 的机制（此前单日累计 7200+ 张 / 约 540MB）；
  - 支持 FGO 官服（B 服）：`fgo_apple.package` 改为可配置，运行时覆盖 pipeline 的 StartApp/StopApp 包名（官服填 `com.bilibili.fatego`）；
  - 补齐 README、requirements.txt、.gitignore。

## 10. 新增关卡指南（给魔改 / 给 AI 照做）

适用于「冠位戴冠战」这一类：主界面横幅 → 职阶页选职阶 → 关卡列表找目标 → 点关卡 → 确认弹窗 → 任务开始 → 助战选择。「剑冠位战」「额外职阶II」两关共用同一套 pipeline 节点，只靠 `fgo_common/stages.json` 的 `overrides` 换模板。所以**多数新关卡只需要裁 4 张模板图 + 在 `stages.json` 加一条记录，不用改 Python 代码**。

### 10.1 涉及的文件（都在 `daily-auto/` 下）

| 文件 | 你要做什么 |
|---|---|
| `fgo_common/stages.json` | 加一条关卡记录（§10.4），界面「指定关卡」下拉框会自动出现它的 `name` |
| `fgo_common/resource/image/` | 放新模板图（§10.2、§10.3） |
| `fgo_common/resource/pipeline/stage_saber.json` | 一般不用动；关卡套路不同时才改/加节点（§10.6）。`pipeline/` 下所有 `*.json` 会自动加载 |
| `fgo_common/resource/pipeline/common.json` | 通用节点（`失败_关闭FGO` 等），不用动 |
| `modules/fgo_stage/run.py` / `fgo_kit.py` | 不用动（`fgo_kit.missing_stage_nodes()` 会自动校验你加的引用） |

### 10.2 要裁的 4 类模板

| 角色（建议文件名） | 裁什么 | 由哪个节点用（写在 `overrides` 里） | 注意 |
|---|---|---|---|
| 职阶选中卡片<br>`class_<职阶>.png`<br>（例 `class_saber_text.png`） | 职阶页左侧**当前选中卡片槽位**里的两行字：职阶名 + 英文名（如「剑士 / Grand Duel [Saber]」） | `步骤_职阶_判断目标` | **不要**裁上方共用标题「冠位戴冠战」，也**不要**带上上下相邻的暗色卡片行；判断目标节点的 ROI 固定 `[120,318,310,100]` |
| 目标关卡行<br>`quest_<关卡>.png`<br>（例 `quest_name_saber.png`、`extra2_water_vii.png`） | 关卡列表里目标那一行的「难度后缀 + 右侧『推荐等级 100★★★』」 | `步骤_关卡列表_点击关卡` | **不含共用前缀「冠位钻研战〔…〕」**（否则每一行都高分）；只对应你要打的最高难度那一行 |
| 列表锚点<br>`list_<职阶>.png`<br>（例 `list_saber_title.png`） | 列表里任意普通关卡都有的前缀「冠位钻研战〔职阶〕」 | `步骤_关卡列表_滑动找关卡` | 只表示「已在关卡列表页、目标行还没露出来」，命中就继续上滑找 |
| 底部回拉锚点<br>`<职阶>_kaisutei.png`<br>（例 `saber_kaisutei_title.png`） | 列表最底部的「冠位认定战〔职阶〕」标题 | `步骤_关卡列表_底部回拉` | 滑到底只剩认定战时触发回拉；它**不是**目标模板（不要选认定战） |

### 10.3 怎么裁图（1920 截图 → 1280 坐标）

1. 在模拟器/真机上手动把 FGO 走到需要的画面并截图（至少三张）：职阶页选中目标职阶、关卡列表里目标行露出的画面、列表滑到底只剩「冠位认定战」的画面。
2. 设备截图是 1920×1080，而**所有模板和 ROI 都是 1280×720 系**：把整张截图缩到 1280×720（长边 × 2/3）后再按 `[x, y, w, h]` 的坐标系裁剪；也可以直接拿 `modules/fgo_stage/runtime/debug/vision/*.jpg`（maafw 存的识别帧，用前确认尺寸是 1280×720）。
3. 图片存为 PNG 放 `fgo_common/resource/image/`，文件名小写英文 + 下划线。模板尽量紧凑，**只留目标独有的部分**。
4. 四条原则（详细见 §5.3）：① 不裁共用文字；② ROI 收窄到目标唯一出现的槽位；③ 大块/动态背景要缩小模板；④ 用反例验分（在非目标页面/非目标行上也测，分数要明显低于阈值再定阈值）。
5. 阈值：`步骤_职阶_判断目标` 默认 0.85；目标行/列表锚点/底部回拉通常 0.86~0.9，在 `overrides` 里写 `threshold` 覆盖默认值。

### 10.4 在 `stages.json` 里加一条

在 `fgo_common/stages.json` 的 `"stages": [ ... ]` 里追加一条（下面是示例，关卡名/模板名换成自己的）：

```json
{
  "id": "archer_grand_duel",
  "name": "弓冠位战",
  "desc": "冠位戴冠战 → 弓兵（弓冠位战）→ 关卡列表找最高难度 → 任务开始 → 助战选择（之后交给 BBC）",
  "entry": "步骤_主界面_开始",
  "confirm_node": "步骤_关卡确认弹窗",
  "goal_node": "完成_进入关卡",
  "overrides": {
    "步骤_职阶_判断目标": { "template": "class_archer_text.png" },
    "步骤_关卡列表_点击关卡": { "template": "quest_name_archer.png", "threshold": 0.88 },
    "步骤_关卡列表_滑动找关卡": { "template": "list_archer_title.png", "threshold": 0.88 },
    "步骤_关卡列表_底部回拉": { "template": "archer_kaisutei_title.png", "threshold": 0.9 }
  },
  "ok_texts": ["已完成", "疑似缺少关卡刷本所需道具"]
}
```

- `id`：内部唯一标识（ASCII 小写下划线）；`name`：界面「指定关卡」下拉框显示的文字，`config.json` 的 `fgo_stage.stage` 存的也是它。
- `entry`：起点节点；`confirm_node`：出现即说明「已点中关卡、到了确认弹窗」的节点（`仅验证选关` 走到这里就停；运行时会把这个节点的 `next` 覆写成空，不点任务开始）；`goal_node`：正式开打的终点（`完成_进入关卡`，识别右上角「助战选择」）。
- `overrides`：`节点名 → 要覆盖的字段`，运行时作为 `pipeline_override` 传给 maafw。值里可以写 `template` / `threshold` / `next` / `roi` / `pre_delay` 等任意节点字段；没写的沿用 pipeline 原值。键必须是 `pipeline/*.json` 里真实存在的节点名。
- `ok_texts`：BBC「脚本停止！」弹窗正文包含其中任意一段即算正常完成。冠位战类关卡打完后弹「疑似缺少关卡刷本所需道具…（如白纸本次数等）」属正常收尾；新关卡的 BBC 脚本如果收尾文案不同，把文案片段加进来。
- 下划线开头的键（如 `_overrides说明`）只是注释，`fgo_kit` 会忽略。

### 10.5 校验与真机测试

1. **静态校验**（在 `daily-auto` 目录下）：
```bat
.venv\Scripts\python.exe -c "import fgo_kit; [print(s['name'], fgo_kit.missing_stage_nodes(s)) for s in fgo_kit.load_stages()]"
```
每条后面是 `[]` 就说明 `entry / confirm_node / goal_node`、`overrides` 里的节点名、`overrides` 引用的模板图全都存在；不是 `[]` 会写出缺什么（`模板=xxx.png` 或 `overrides=步骤_xxx`）。`fgo_stage` 每次启动前也会自动做这项校验。
2. **界面验证**：重新打开界面 → 勾选「FGO 刷关卡（BBC）」（会自动取消搓苹果）→ 右侧「指定关卡」选新关卡 →「结束判定」选 **`仅验证选关`** → 点开始。它会导航到「点中关卡（确认弹窗 / 风暴罐不足提示）」就结束，**不耗体力、不点任务开始**；日志里的「经过节点」会显示实际走过的节点。命令行同样：`python orchestrator.py --flow daily`（按 `flow.json` 的勾选和 `config.json` 里 `fgo_stage.confirm_mode` 跑）。
3. **失败排查**：看 `modules/fgo_stage/runtime/debug/vision/` 里最后的识别帧（带匹配框）、`debug/on_error/` 全屏图、`debug/maafw.log`；每次开跑前会自动清空，只留最近一轮。
4. 验证通过后把「结束判定」改回「等待 BBC 完成」即可正常刷。

### 10.6 关卡套路不同时怎么改节点

如果新关卡仍是「主界面横幅 → 职阶页点箭头切职阶 → 关卡列表（上滑/回拉）→ 确认弹窗 → 任务开始 → 助战选择」，只换模板 + `overrides` 就够。
如果不一样（例如要先往下滑、要先切页签、要选另一个入口），就在 `fgo_common/resource/pipeline/stage_saber.json` 加/改节点（或新建 `stage_<name>.json` 放同目录，会被自动加载），然后把 `stages.json` 的 `entry` 指向新入口、`overrides` 指向新节点。

节点字段（maafw `TemplateMatch` 语义）：

- `recognition: "TemplateMatch"`，`template`（图片名，字符串或数组），`roi: [x,y,w,h]`（必须在 1280×720 内，越界直接不命中），`threshold`（数值或与 template 等长的数组）
- `action`：`Click`（可加 `target: [x,y,1,1]` 指定固定点击点，不写就点模板匹配中心）／`Swipe`（`begin`、`end` 写 `[x,y,1,1]`，`duration` 毫秒）／`DoNothing`（只识别不点击）
- `pre_delay` / `post_delay`（毫秒，等动画或页面切换）、`max_hit`（递归执行次数上限）、`timeout`（毫秒，超时走 `on_error`）
- `next`：按顺序尝试的候选节点；`[JumpBack]节点名` 表示「识别到就处理、再回到原流程」（弹窗处理器）。**正向节点必须排在 `[JumpBack]` 之前**
- `on_error`：一般写 `["失败_关闭FGO"]`（超时自动关游戏收尾）
- 抄现成的写法（`stage_saber.json`）：
  - 列表上滑找关：`Swipe` 手指从下往上（`begin [850,560]` → `end [850,240]`，列表向上翻），锚点模板命中才滑，`next` 是 `[点击关卡, 滑动找关卡, 底部回拉]` 三候选；
  - 滑到底回拉：锚点为「冠位认定战」标题，`Swipe` 手指从上往下（`begin [850,300]` → `end [850,470]`）拉回一点再找；
  - 过场动画：点横幅进职阶页约 3s 入场动画，期间点击会被吞，`步骤_职阶_判断目标` 带 `pre_delay: 2800`；
  - 确认弹窗认「取消」按钮（AP 不足时按钮会变成「回复AP」），`步骤_点击任务开始` 认「任务开始」按钮。
- 新建的 JSON 里节点不要和已有节点重名；`overrides` 只写要覆盖的字段，其余继承 pipeline 原定义。

### 10.7 常见失败速查

| 现象 | 原因 / 处理 |
|---|---|
| 关卡列表一直滑到超时 | 滑动锚点模板混了共用文字或裁太大（重裁）；或目标行模板阈值太高、行没露全 |
| 职阶页选错卡片 / 一直转不停 | 选中卡片模板包含了标题「冠位戴冠战」或相邻暗色行 → 只裁选中槽位两行字，ROI `[120,318,310,100]` |
| 点横幅后直接失败 | 职阶页入场动画没等完（保留 `pre_delay: 2800`）；或横幅模板漂移 |
| 卡在「冠位认定战」那行 | 底部回拉模板/阈值不对，或回拉节点没接进 `next` |
| 点中关卡后等不到确认弹窗 | AP<40 时按钮是「回复AP」；或目标行模板把共用的「冠位钻研战」裁进去了，点错了行 |
| `仅验证选关` 提示风暴罐/白纸不足 | 正常：已点中目标关卡，`仅验证选关` 记成功、正式 BBC 模式记失败 |
| `missing_stage_nodes` 报 `模板=xxx.png` | 模板没放进 `fgo_common/resource/image/` 或文件名拼错（区分大小写） |
| `missing_stage_nodes` 报 `overrides=步骤_xxx` | `overrides` 里的节点名在 pipeline 中不存在（拼错或已改名） |

把这一节和 1280×720 截图一起发给 AI，它就能据此裁模板、定 ROI 并写好 `overrides`。

---

## 11. 许可证

未附开源许可证，默认保留所有权利；如需商用或二次分发请先联系作者。仅限个人学习与自用。

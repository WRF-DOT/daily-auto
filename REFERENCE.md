# DailyAuto 参考手册（字段表 · 方法名表）

> 日常使用看 [README.md](README.md)；这里给「改配置 / 改代码 / 把仓库交给 AI 帮忙配」的人（和 AI）查名字用。
> 想改配置又不想自己翻：把本文件 + `README.md` + `config.example.json` 一起交给 AI，让它按你机器上的实际路径填 `config.json`。

## 1. 文件一览

| 文件 | 是否入库 | 作用 |
|------|----------|------|
| `config.json` | 否（`.gitignore`，首次运行由 `config.example.json` 自动复制生成） | 本机配置：`common` 装机参数 + 各步骤玩法选项。含个人路径，**不要提交 / 不要发给别人** |
| `config.example.json` | 是 | 配置模板：路径 / FGO 包名留空，其余填通用默认值 |
| `flow.json` | 是 | 流程定义：`default` 默认流程、`stop_on_fail`、各 flow 的步骤勾选状态（搓苹果 / 刷关卡互斥状态也记在这里） |
| `fgo_common/stages.json` | 是 | 刷关卡注册表，GUI「指定关卡」下拉框数据源 |
| `modules/<步骤id>/module.json` | 是 | 步骤名 / 说明 / 字段；字段带 `shared` 表示读 `common`，带 `hidden` 表示内部字段不显示 |
| `fgo_common/resource/pipeline/*.json` | 是 | MaaFramework pipeline（FGO 导航与点击） |
| `fgo_common/resource/image/*.png` | 是 | FGO 模板图（按 1280×720 画面尺寸） |

配置读取优先级（`merged_params` / `_params_of` 一致）：`common` 里 `shared` 字段的值（`load_common` 补默认值 + 留空推导） → 步骤自身 `module.json` 的其他字段默认值 → `config.json` 步骤段的显式值覆盖。

## 2. `config.json` → `common` 字段表（设置页 28 项）

唯一声明处：`common_config.py` 的 `FIELDS`。路径 / 包名等默认留空并标为必填；运行启用步骤前 `required_missing()` 会检查，缺少时 GUI 自动跳到设置页并标红。

| 设置页分组 | 键 | 中文名 | 类型 | 默认 | 必填 | 说明 |
|---|---|---|---|---|---|---|
| MuMu 模拟器 · ADB | `mumu_manager` | MuMuManager 路径 | text | | 是 | `<MuMu 安装目录>\nx_main\MuMuManager.exe` |
| MuMu 模拟器 · ADB | `mumu_index` | MuMu 实例索引 | number | `1` | | 多开时按 MuMu 里的序号填，默认 1 |
| MuMu 模拟器 · ADB | `adb_path` | ADB 路径 | text | | 是 | `<MuMu 安装目录>\shell\adb.exe` |
| MuMu 模拟器 · ADB | `adb_port` | ADB 端口 | number | `16416` | | 连接地址固定 `127.0.0.1:<端口>`（`shared: adb_address` 由它派生） |
| FGO | `fgo_package` | FGO 游戏包名 | text | | 是 | 官服（B服）`com.bilibili.fatego`；vivo 渠道服 `com.bilibili.fgo.vivo` |
| FGO 刷关卡 · BBchannel | `bbc_exe` | BBC 程序路径 | text | | 是 | `<BBchannel>\dist\BBchannel64\BBchannel.exe` 或 `启动.cmd` |
| FGO 刷关卡 · BBchannel | `bbc_cwd` | BBC 工作目录 | text | | | **留空自动从 `bbc_exe` 推导**（向上找含 `scripts_settings.json` 的目录，否则按 `dist\BBchannel64` 约定回退）；手动填了就用填的 |
| 明日方舟 · MAA | `maa_exe` | MAA.exe 路径 | text | | 是 | `<MAA 目录>\MAA.exe` |
| 明日方舟 · MAA | `maa_gui_log` | gui.log 路径 | text | | | **留空自动推导**：`<maa_exe 所在目录>\debug\gui.log` |
| 明日方舟 · MAA | `ark_package` | 方舟包名 | text | `com.hypergryph.arknights` | | 默认即官服 |
| 明日方舟 · MAA | `maa_link_btn_x` | Link Start 按钮 X 比例 | number | `0.187` | | 按钮在 MAA 窗口里的相对位置（0~1） |
| 明日方舟 · MAA | `maa_link_btn_y` | Link Start 按钮 Y 比例 | number | `0.934` | | 同上 |
| 终末地 · 启动器 / MAAEnd | `endfield_launcher` | 终末地启动器路径 | text | | 是 | `<鹰角启动器目录>\Launcher.exe` |
| 终末地 · 启动器 / MAAEnd | `endfield_btn_x` | 开始游戏按钮 X 比例 | number | `0.838` | | 启动器窗口内相对位置（0~1） |
| 终末地 · 启动器 / MAAEnd | `endfield_btn_y` | 开始游戏按钮 Y 比例 | number | `0.875` | | 同上 |
| 终末地 · 启动器 / MAAEnd | `endfield_title_wait` | 标题画面等待(秒) | number | `30` | | 游戏窗口出现后等多久再点屏幕中心 |
| 终末地 · 启动器 / MAAEnd | `endfield_title_click` | 标题画面自动点击 | select | `是` | | 选项：`是` / `否（手动）` |
| 终末地 · 启动器 / MAAEnd | `maaend_exe` | MaaEnd.exe 路径 | text | | 是 | `<MaaEnd 目录>\MaaEnd.exe` |
| 终末地 · 启动器 / MAAEnd | `maaend_dir` | MaaEnd 目录 | text | | | **留空自动推导**：`maaend_exe` 所在目录 |
| 终末地 · 启动器 / MAAEnd | `maaend_btn_x` | 开始任务按钮 X 比例 | number | `0.601` | | MaaEnd 窗口内相对位置（0~1） |
| 终末地 · 启动器 / MAAEnd | `maaend_btn_y` | 开始任务按钮 Y 比例 | number | `0.951` | | 同上 |
| 超时 · 收尾 | `timeout_mumu_start` | 启动 MuMu 超时(秒) | number | `90` | | |
| 超时 · 收尾 | `timeout_mumu_stop` | 关闭 MuMu 超时(秒) | number | `90` | | |
| 超时 · 收尾 | `timeout_maa` | MAA 超时(秒) | number | `2400` | | 实测约 18 分钟 |
| 超时 · 收尾 | `timeout_bbc` | BBC 超时(秒) | number | `10800` | | 一天多把、还要等挂助战 |
| 超时 · 收尾 | `timeout_maaend` | MaaEnd 超时(秒) | number | `7200` | | 实测约 68 分钟 |
| 超时 · 收尾 | `timeout_endfield` | 终末地进游戏超时(秒) | number | `240` | | |
| 超时 · 收尾 | `cleanup_kill` | 收尾要关闭的进程 | text | `MaaEnd.exe,go-service.exe,cpp-algo.exe,Endfield.exe,Games.exe,GamesPerf.exe,PlatformProcess.exe` | | 英文逗号分隔 |

> 空值规则：`config.json` 里缺键或写成空字符串 → 取 `FIELDS.default`；路径类默认就是空（不再回退到任何作者本机路径），随后只有标了 `derive` 的三项会在留空时按上面的规则自动推导。

## 3. `config.json` → 各步骤玩法字段（只有这些显示在步骤面板）

| 步骤 | 键 | 标签 | 类型 | 默认 | 说明 |
|---|---|---|---|---|---|
| `fgo_apple` | `skip_low_ap` | 体力不足时 | select | `自动` | 选项：`自动`（跳过，状态 skipped） / `直接判失败` |
| `fgo_stage` | `stage` | 指定关卡 | select | `剑冠位战` | 选项来自 `fgo_common/stages.json` 的 `name`（`options_file`） |
| `fgo_stage` | `confirm_mode` | 结束判定 | select | `等待 BBC 完成` | 选项：`等待 BBC 完成` / `仅验证选关`（只到确认弹窗，不耗体力） |
| `ark_maa` | `confirm_mode` | 结束判定 | select | `等待全部任务完成` | 选项：`等待全部任务完成` / `仅验证开始任务`（联调） |
| `maaend_run` | `confirm_mode` | 完成判定 | select | `等待全部任务完成` | 选项：`等待全部任务完成` / `仅验证开始任务`（联调） |

其他步骤（`mumu_start` / `fgo_start` / `mumu_stop` / `endfield_launch` / `cleanup`）面板为空，所有参数走 `common`。

## 4. `flow.json`

```json
{
  "default": "daily",
  "stop_on_fail": true,
  "flows": {
    "daily":  { "name": "每日全套", "steps": [ { "id": "mumu_start", "enabled": true }, ... ] },
    "selftest": { "name": "自检（只跑收尾）", "steps": [ { "id": "cleanup", "enabled": true } ] }
  }
}
```

- `steps[].id` = `modules/` 下的目录名；GUI 只展示 `daily`，勾选变化即时写回。
- 互斥：`app.py` 的 `EXCLUSIVE = ("fgo_apple", "fgo_stage")`。

## 5. `fgo_common/stages.json`（关卡注册表）

| 字段 | 说明 |
|---|---|
| `id` | 关卡内部标识（英文） |
| `name` | 显示名，也是 GUI 下拉框选项与 `config.json` 里 `fgo_stage.stage` 的值 |
| `desc` | 导航流程说明（日志里会打印） |
| `entry` | 导航入口节点名（必须在 pipeline 里存在） |
| `confirm_node` | 关卡确认弹窗节点名（`仅验证选关` 模式在此停下） |
| `goal_node` | 目标节点名（到达即视为选关成功，`等待 BBC 完成` 模式下是进入助战界面） |
| `ok_texts` | 数组；BBC「脚本停止！」弹窗正文含任意片段即算完成 |
| `overrides` | 对象；键为 pipeline 节点名，值为覆盖字段（`template` / `threshold` 等），运行时作为 `pipeline_override` 传给 maafw，让多关卡共用节点只换模板 |

`fgo_kit.missing_stage_nodes(stage)` 会校验 `entry` / `confirm_node` / `goal_node` 是否都存在于 `fgo_common/resource/pipeline/*.json`，并校验 `overrides` 里的节点名与 `template` 指向的模板图文件是否存在，`fgo_stage` 启动时先校验再执行。

当前两条关卡：
- `id=saber_grand_duel`，`name=剑冠位战`：`步骤_职阶_判断目标`→`class_saber_text.png`、`步骤_关卡列表_点击关卡`→`quest_name_saber.png`、`步骤_关卡列表_滑动找关卡`→`list_saber_title.png`、`步骤_关卡列表_底部回拉`→`saber_kaisutei_title.png`；`ok_texts=["已完成", "疑似缺少关卡刷本所需道具"]`。
- `id=extra2_grand_duel`，`name=额外职阶II`：`步骤_职阶_判断目标`→`class_extra2_text.png`、`步骤_关卡列表_点击关卡`→`extra2_water_vii.png`、`步骤_关卡列表_滑动找关卡`→`list_extra2_title.png`、`步骤_关卡列表_底部回拉`→`extra2_kaisutei_title.png`；`ok_texts` 同上。

新增关卡：`stages.json` 加一条（`overrides` 指到新模板）→ `pipeline/` 复用/新增节点 → `image/` 放模板图 → 跑 `missing_stage_nodes()` 确认引用存在。

## 6. `module.json` 字段规范

| 键 | 说明 |
|---|---|
| `key` | 字段键；也是 `run(ctx)` 里 `ctx.params[key]` 的名字 |
| `label` / `type` / `default` / `options` / `options_file` / `hint` | 界面渲染与默认值（`type`: `text` / `number` / `select`） |
| `shared` | 值为 `common_config.FIELDS` 里的键：运行时从 `common` 取；步骤面板不显示（`shared: "adb_address"` 特殊，由 `adb_port` 拼成 `127.0.0.1:<port>`） |
| `hidden` | `true` 时步骤面板不显示，仅供内部/历史兼容（如 `fgo_start/fgo_apple` 的 `entry`） |

带了 `shared` 的字段在 `module.json` 里**不再写 `default`**（统一由 `FIELDS` 管），避免两处不同步和泄露本机路径。

## 7. FGO pipeline 节点表

模板 / 坐标均按 1280×720；`*` 表示 `[JumpBack]` 弹窗处理器。

| 文件 | 节点 | 作用 |
|---|---|---|
| `common.json`（通用弹窗与兜底） | `步骤_引导点击` | 标题/引导页「点击屏幕」 |
| | `步骤_关闭vivo弹窗` | vivo 渠道服专用弹窗 |
| | `步骤_点击开始更新` | 资源更新弹窗 |
| | `步骤_领取关闭弹窗` | 底部「关闭」类弹窗（`gift_close` / `ok_btn` / `fp_close`，阈值 0.8/0.8/0.9） |
| | `步骤_关闭右上角弹窗` | 右上角「×」弹窗（`x_box_1/x_box_2/x_announce/x_tips`） |
| | `步骤_点击屏幕开始` | 启动页点击 |
| | `失败_关闭FGO` | StopApp：任何节点超时的兜底 |
| `start.json` | `FGO_启动` | StartApp 启动 FGO，next 挂全部 `*` 弹窗处理器 |
| | `到达主界面` | 识别左下角体力加号 `ap_plus`，`fgo_start` 的成功节点 |
| `apple.json` | `步骤_进入主界面入口` | 全屏识别「已主界面 / 右上角×」并关弹窗，进搓苹果主流程 |
| | `步骤_进入主界面点加号` → `步骤_点击兑换树苗` | 开行动力回复面板、兑换青铜树苗 |
| | `步骤_检查体力不足` | AP<40 时的 StopApp 分支（`fgo_apple` 判 skipped） |
| | `步骤_点击加号箭头` → `步骤_点击交换` → `步骤_关闭成功提示` | 拉满兑换数、交换、关提示 |
| | `完成_关闭FGO` | StopApp：搓苹果成功节点 |
| `stage_saber.json` | `步骤_主界面_开始` | 主界面识别 + 关弹窗；有横幅 → `步骤_寻找冠位戴冠战横幅`，无则 `步骤_主界面_滑动找横幅` |
| | `步骤_主界面_滑动找横幅` | 上滑找横幅（自循环最多 6 次） |
| | `步骤_寻找冠位戴冠战横幅` | 点横幅进职阶页 |
| | `步骤_职阶_判断目标` | 在选中卡片槽位窄 ROI `[120,318,310,100]` 里识别选中卡两行文字（不含共用标题「冠位戴冠战」；模板按关卡 overrides：`class_saber_text.png` / `class_extra2_text.png`，阈值 0.85）；命中后 `pre_delay 2800` 等入场动画再点「挑战」；否则 `步骤_职阶_点向上箭头` |
| | `步骤_职阶_点向上箭头` | 循环切职阶卡片找到目标职阶 |
| | `步骤_关卡列表_点击关卡` | 识别最高难度行（`quest_name_saber.png` / `extra2_water_vii.png`，阈值 0.88）点击，next 接确认弹窗/道具不足提示 |
| | `步骤_关卡列表_滑动找关卡` | 上滑找后续关卡（模板为列表标题锚点 `list_saber_title.png` / `list_extra2_title.png`，阈值 0.88，自循环最多 8 次） |
| | `步骤_关卡列表_底部回拉` | 滑到底只剩「冠位认定战」时下拉回拉（模板 `saber_kaisutei_title.png` / `extra2_kaisutei_title.png`，阈值 0.9 / 0.88，最多 3 次） |
| | `步骤_道具不足提示` | 识别「挑战该任务所需 风暴罐 不足」弹窗关闭按钮 `btn_close_ok.png`（阈值 0.85）；仅验证选关算通过 |
| | `步骤_关卡确认弹窗` | 识别「取消」按钮（`confirm_node`，`仅验证选关` 在此止） |
| | `步骤_点击任务开始` | 点「任务开始」`btn_quest_start` |
| | `完成_进入关卡` | 识别「助战选择」标题 `support_title`（`goal_node`） |

**模板选取原则**：模板不要包含多处共用的文字（标题/前缀，如「冠位戴冠战」「冠位钻研战〔…〕」），只裁目标独有部分（选中卡片两行字、难度后缀+推荐等级★）；ROI 收紧到目标唯一出现的槽位（如选中卡片 `[120,318,310,100]`）；大块/动态背景（水纹、光效）模板要缩成紧凑文字小块并实测实跑帧分数；用非目标页/非目标行做反例，确认分数与阈值有足够间隔（换区域解决误判，不靠硬抬阈值）。

约定：各节点 `next` 里**正向节点必须排在 `[JumpBack]弹窗处理器` 之前**，否则会误点弹窗按钮造成死循环。

## 8. 方法名表（按文件）

### `common_config.py`

| 名称 | 作用 |
|---|---|
| `FIELDS` | 28 个 common 字段的唯一声明（key/group/label/type/default/required/derive/hint/options） |
| `field_label(key)` / `field_def(key)` | common 键 → 中文名 / 字段定义 |
| `grouped_fields()` | `[(组标题, [字段...]), ...]`，设置页渲染用 |
| `default_common()` | `{key: default}` 全量默认值 |
| `load_common(config_doc)` | 取 `config.json` 的 `common`：缺/空 → 默认值，数字归一化，再对 `bbc_cwd` / `maa_gui_log` / `maaend_dir` 留空自动推导 |
| `resolve(common, field)` | `module.json` 字段按 `shared` 取 common 值；`adb_address` 由 `adb_port` 拼出；非 shared 返回 `None` |
| `required_missing(common, fields)` | 某步骤字段里用到的必填 common 项还空着哪些 → `[(键, 中文名)]` |
| `ensure_config_file(config_path)` | `config.json` 不存在时从 `config.example.json` 复制（首次运行自动生成） |
| `_derive_bbc_cwd` / `_derive_maa_gui_log` / `_derive_maaend_dir` | 三个留空推导器（见第 2 节） |
| `_norm_number(v, default)` | 数字字段归一化（int/float 按默认值类型） |

### `app.py`

| 名称 | 作用 |
|---|---|
| `badge_text_style(st)` | 步骤状态（pending/running/done/skipped/failed/stopped）→ 徽标文字与样式 |
| `load_json(p)` / `save_json(p, data)` | 读写 UTF-8 JSON |
| `StepRow` | 左侧步骤行：勾选框 + 名称 + 状态徽标；`set_badge` / `select` / 点击发 `clicked(sid)` |
| `MainWindow` | 主窗口（`QStackedWidget`：0 主界面 / 1 设置页） |
| `MainWindow._load_meta()` → `_populate_steps()` | 读 `modules/<id>/module.json`；重建步骤列表 |
| `MainWindow._select_step(sid)` | 切换选中步骤，只渲染非 shared / 非 hidden 字段；没有可改项时显示 `shared_note` |
| `MainWindow._params_of(sid)` | 合并参数（界面展示用）：shared 解析 + 默认值 + `config.json` 步骤段覆盖 |
| `MainWindow._make_editor` / `_on_edit_done` / `_save_param` | 生成下拉/输入框；编辑后写回 `config.json` 步骤段 |
| `MainWindow._on_toggle(sid, on)` / `_set_all(on)` | 勾选步骤：FGO 两项互斥并写回 `flow.json`；全选默认搓苹果 |
| `MainWindow._on_settings_btn` / `_enter_settings` / `_leave_settings` / `_cancel_settings` / `_save_settings` | 设置页进入（窗口内跳转）/ 返回 / 保存并返回 |
| `MainWindow._missing_setup(step_ids)` | 启用的步骤里必填设置缺失情况 → `[(sid, 步骤名, [(键, 中文名)])]` |
| `MainWindow._on_main_clicked` / `_start_run` / `_stop_run` | 开始（先查缺配置：有则跳设置页标红）/ 停止（向编排器 stdin 写 `stop`） |
| `MainWindow._drain_proc` / `_take_stdout_bytes` / `_handle_event` / `_finish_run` / `_force_kill_if_needed` | 读编排器事件流、更新徽标/日志/状态；8 秒未停强杀 |
| `MainWindow.append_log(msg, level, prefix)` | 往日志框追加带时间戳的 HTML 行 |
| `MainWindow.closeEvent` | 关窗前请求编排器停止 |
| `SettingsPage` | 设置页（嵌在主窗口内），按 `grouped_fields()` 渲染 28 项 |
| `SettingsPage.load(config_doc)` / `_restore_defaults()` | 按原始配置回填（留空推导项保持空、显示占位提示）/ 恢复默认 |
| `SettingsPage.mark_missing(keys)` / `clear_marks()` | 把缺失必填项标红并在页头列出中文名 / 清除标记 |
| `SettingsPage._on_save()` | 校验数字；必填仍空时先弹框列清单确认（默认「否」并标红）；通过则发 `saveRequested` |
| `_bring_to_front(w)` | 启动后置顶约 1.2 秒再取消置顶 |
| `_activate_existing()` | 已有实例时把旧窗口带到前台 |
| `main()` | 单实例锁（`QLockFile`）→ 创建窗口 → 进入事件循环 |

### `orchestrator.py`

| 名称 | 作用 |
|---|---|
| `StopRequested` | 用户停止时抛出的异常（`Ctx.check_stop` / `sleep` / `wait_until` 触发） |
| `Ctx` | 传给模块 `run(ctx)` 的上下文：`id` / `dir` / `root` / `params`；`log/ok/warn/err`、`stopped()`、`check_stop()`、可中断 `sleep(sec)`、`wait_until(cond, timeout, ...)` |
| `Orchestrator._file_log(ev)` / `emit(ev)` | 写 `logs/YYYY-MM-DD.log`；按 `events` 模式输出 JSON 行或人类可读文本 |
| `Orchestrator.load_module(step_id)` | 读 `module.json` 并动态加载 `run.py` → `(meta, mod, mdir)` |
| `Orchestrator.merged_params(step_id, meta)` | 字段默认值 → shared 取 common（`load_common` + `resolve`）→ `config.json` 步骤段覆盖 |
| `Orchestrator.run(flow_id)` | 跑流程：先预检必填设置（缺则各步报 failed 并直接结束）→ 逐步 `mod.run(ctx)` → 发 `run_start/step_start/log/step_end/run_end` |
| `_stdin_watcher(stop_event)` | 轮询读 stdin 的 `stop` 指令（`PeekNamedPipe` / `kbhit`，避免阻塞读导致 OpenBLAS 死锁） |
| `main()` | 解析 `--flow` / `--events` / `--list`，启动编排并返回退出码（0 成功 / 2 停止 / 1 失败） |

### `fgo_kit.py`

| 名称 | 作用 |
|---|---|
| `load_stages()` | 读 `fgo_common/stages.json` 的 `stages` 列表 |
| `stage_by_name(name)` | 按 `name` 取关卡，找不到抛 `ValueError` 并列出可选名 |
| `STAGE_NODE_KEYS` / `missing_stage_nodes(stage)` | 校验关卡引用的 `entry/confirm_node/goal_node` 是否存在于 pipeline |
| `pipeline_nodes()` | 汇总 `pipeline/*.json` 全部节点定义 |
| `package_overrides(pkg)` | 生成覆盖：所有 `StartApp`/`StopApp` 节点统一改包名 `pkg` |
| `clean_debug(runtime)` | 运行前清空 `runtime/debug/vision`、`runtime/debug/on_error`、`maafw.log` |
| `FgoSession.__init__(ctx)` | 持有 `ctx` / `runtime` / controller / tasker |
| `FgoSession.connect()` | 导入 maafw → 加载资源 bundle → 覆盖包名 → `adb connect` → 连接并截图校验 |
| `FgoSession.run(entry, pipeline_override=None)` | `post_task` 跑入口节点；用户停止时中断任务并关游戏；返回 `(ok, 经过节点名列表, 耗时)` |
| `FgoSession.close_app()` | 通过同一个 controller `post_stop_app(pkg)` 关游戏 |

### `winutil.py`

| 名称 | 作用 |
|---|---|
| `process_exists` / `kill_process` / `kill_pid` / `pids_of` / `kill_adb` | 进程存在判断、结束、取 PID；清 adb |
| `WinInfo` | 窗口信息对象（hwnd/title/cls/pid/visible/rect，`width/height/area`） |
| `get_rect` / `class_name` / `title_of` / `get_pid` / `_text` | 单个窗口信息读取 |
| `enum_windows` / `window_by_pid` / `find_windows` / `window_of_process` / `hwnd_set` / `wait_new_window` | 窗口枚举与查找、等待新窗口出现 |
| `restore` / `activate` / `wait_window_ready` | 恢复显示、置前（含点击标题栏兜底，FGO 回合不要用）、等窗口尺寸稳定 |
| `click(x, y)` / `click_rel(hwnd, fx, fy)` / `click_center(hwnd)` | 真实鼠标点击（`mouse_event`），`click_rel` 按窗口比例坐标 |

### 各步骤 `modules/<id>/run.py`

| 模块 | 入口 | 关键内部函数 / 类 |
|---|---|---|
| `mumu_start` | `run(ctx)` | `_mumu_info`（读实例信息）、`_port_open`、`_adb_path`、`_adb_connect`、`_boot_completed` |
| `mumu_stop` | `run(ctx)` | `_mumu_info` |
| `fgo_start` | `run(ctx)` | 用 `FgoSession` 跑 `FGO_启动`，成功节点 `到达主界面` |
| `fgo_apple` | `run(ctx)` | 用 `FgoSession` 跑 `步骤_进入主界面入口`；`步骤_检查体力不足` → skipped |
| `fgo_stage` | `run(ctx)` | `_ncc_find`（BBC 开始按钮匹配）、`_safe_click`、`_click_dialog_ok`（免责声明）、`_ensure_onscreen`、`_bring_front`、`_start_bbc`、`_click_bbc_start`、`_img_diff`、`_wait_bbc_done`（只查标题不截图）、`_close_bbc` |
| `ark_maa` | `run(ctx)` | `LogTail`（增量读 gui.log）、`_wait_unlocked`（等 MAA 自检 `InterruptLock: depth=0`）、`_wait_stable` |
| `endfield_launch` | `run(ctx)` | 经 `Launcher.exe` 点「开始游戏」→ 等 `Endfield` 窗口 → 等 `title_wait` → 点屏幕中心 |
| `maaend_run` | `run(ctx)` | `NewestLogTail`（跟踪 `debug/` 最新日志）、`_short` |
| `cleanup` | `run(ctx)` | 按 `cleanup_kill` 逐个结束并复查 |

统一约定：`run(ctx)` 返回 `("done"|"skipped"|"failed", "摘要")`（字符串简写也行）；参数在 `ctx.params`（见第 2/3 节）；长等待用 `ctx.sleep` / `ctx.check_stop` 以便随时停止。

## 9. 常见改动入口

| 想做 | 改哪里 |
|---|---|
| 加一个装机参数（设置页多一项） | `common_config.FIELDS` 加一条 → 在相关 `module.json` 字段写 `"shared": "<键>"` → `config.example.json` 补默认值（`config.json` 下次加载自动补） |
| 加一个玩法选项（步骤面板多一项） | 该步骤 `module.json` 的 `fields` 加 `key/label/type/default/options`（不带 `shared`）→ `config.example.json` 步骤段补默认值 |
| 加一个步骤 | 新建 `modules/<id>/{module.json,run.py}` → `flow.json` 的 `daily.steps` 加 `{ "id": "<id>", "enabled": true }` |
| 加一个关卡 | 见第 5 节 |
| 加一个弹窗模板 | `image/` 放 `<按钮名>.png` → 对应节点的 `template` 数组追加文件名、`threshold` 追加阈值（0.8~0.85） |
| 更新文档 / 发布 | 改 `README.md`、本文件与 `APP_VER`（仅在用户可见能力变化时升版本号） |

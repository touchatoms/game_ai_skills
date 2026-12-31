# 游戏 AI 技能使用手册

选自己的岗位，把**安装提示词**整段发给 AI。装好后，复制任务示例，换成自己的文件名、路径和版本号即可使用。

| 岗位 | 安装范围 | 可以完成的任务 |
| --- | --- | --- |
| [美术](#美术) | [只装美术 4 项](#安装美术技能) | 拆 UI 组件、制作 PSD、主题重绘、制作或修复 Spine 动画 |
| [客户端](#客户端) | [只装客户端 5 项](#安装客户端技能) | OpenSpec 与引擎界面、版本审查、分支审查、H5 迁移、Unity 资源审查 |

默认安装所选岗位的全部技能，供当前用户的所有项目使用。**只装一项**时，在提示词末尾加一句“本次只安装 `<技能名>` 和它的必要依赖”。只在一个项目中使用时，补充“入口仅安装到项目 `<项目路径>`”。

示例使用 Codex 的 `$技能名`。在 Claude Code 中，改为在消息开头输入 `/技能名`，再接任务描述。安装后如列表未刷新，重新打开会话并检查技能名。

[安装位置与排查](#安装位置) · [归档技能](#客户端归档技能) · [团队协作与贡献](#团队协作与贡献)

## 美术

### 安装美术技能

复制整段给 AI。已有同名技能时，保留本机的定制内容。

```text
请直接安装美术技能。默认安装下面 4 项，不安装其他技能或归档内容。
优先复用本地仓库，没有就从 https://github.com/touchatoms/game_ai_skills.git 获取。
Codex 用 ~/.agents/skills/，Claude Code 用 ~/.claude/skills/。
若我指定了单项或项目路径，按指定范围安装，入口放到对应工具的 skills 目录。
将以下完整目录并排安装，保持原名和内部结构。
- game-ai-ui-component-breakdown
- game-ai-ui-to-psd（依赖同级 game-ai-ui-component-breakdown）
- game-ai-ui-theme-redraw
- game_ai_spine_animate（依赖同级 game-ai-ui-to-psd 和 game-ai-ui-component-breakdown）
先检查同名目录和链接，已有相同版本就复用，遇到本地修改不要覆盖。
逐项核对 SKILL.md 的 name、配套文件和依赖，检查 AI 是否能发现各入口。
安装组件拆解时核对 game-ai-ui-component-breakdown/scripts/ 下的 photoshop_silent.py、photoshop_worker.py 和 photoshop_worker.js。
安装双 PSD 或 Spine 时，检查 game-ai-ui-to-psd/scripts/ 下的 photoshop_verify.py 和
photoshop_verify.jsx、本机 Photoshop 及自动化环境（macOS 的 osascript 或 Windows 的 PowerShell 和 COM）。
安装、重装或升级上述美术技能时，在安装根目录执行本机适配检查（Windows 可用 python）。
仅组件拆解运行 python3 game-ai-ui-component-breakdown/scripts/photoshop_silent.py --check component
双 PSD 或 Spine 运行 python3 game-ai-ui-component-breakdown/scripts/photoshop_silent.py --check psd
报告安装路径、版本、实际连接版本和接口检查结果。macOS 的 --check psd 会从已运行的正式版后台启动或复用同版本第二个专用进程，报告两个 PID。主进程可在前台，禁止回退到主进程。
Windows 要求唯一存活实例，前台时自动等待，切到其他应用后自动恢复，两次状态变化均须提示，无需回复。macOS 独立组件检查要求唯一后台实例。缺少实例或无法调用时保留安装，标明待验证。接口缺失时报告版本和错误。
仅安装主题重绘时跳过上述 Photoshop 检查。
报告每项的安装路径、加载情况和缺少的运行环境。只做安装检查，不开始制作素材。
```

| 想做什么 | 技能原文 | 需要提供 |
| --- | --- | --- |
| [拆分 UI 组件](#拆分-ui-组件) | [game-ai-ui-component-breakdown](game-ai-ui-component-breakdown/SKILL.md) | 效果图、要拆的控件、哪些字要保留 |
| [制作双 PSD 和散图](#制作双-psd-和散图) | [game-ai-ui-to-psd](game-ai-ui-to-psd/SKILL.md) | 效果图、交付目录、可编辑文字和美术字的区分 |
| [按主题逐件重绘](#按主题逐件重绘) | [game-ai-ui-theme-redraw](game-ai-ui-theme-redraw/SKILL.md) | 主题效果图、原散图目录、新的输出目录 |
| [制作或修复 Spine 动画](#制作或修复-spine-动画) | [game_ai_spine_animate](game_ai_spine_animate/SKILL.md) | 参考图或已有工程、动作要求、目标 Runtime 版本 |

生成新素材需要可用的图像生成工具。主题重绘的导出脚本使用 Pillow。双 PSD 和从参考图新制 Spine 还需本机 Photoshop 及 [Python 依赖](game-ai-ui-to-psd/references/scripts.md)（Pillow、NumPy、psd-tools 1.27.x）。导出时会调用 Photoshop 重开临时副本，验证失败或无法调用时停止出包。

### 拆分 UI 组件

```text
使用 $game-ai-ui-component-breakdown，拆分「签到活动.png」里的领取按钮、奖励底板、金币图标和进度条。如需 Photoshop 检查组件，默认静默执行，Windows 前台占用时自动等待，切换应用后自动恢复，暂停和恢复时分别用黄色、绿色图标和独立一行的加粗文字提示我。
按钮去掉文字，进度条分成完整空槽和 100% 填充条。保留原图的圆角、描边和光照方向。
每件单独生成透明 PNG，放到「签到组件/」，附组件清单和各自的生成提示词。
```

验收时隐藏相邻组件，检查边角是否完整、透明边缘有无残色、按钮上是否残留文字。

### 制作双 PSD 和散图

```text
使用 $game-ai-ui-to-psd，把「签到活动.png」做成两份 PSD 和两套散图，交付到「签到交付/」。macOS 默认用同版本第二个 Photoshop 进程，用户可在第一个进程继续工作。
标题“七日签到”单独生成美术字，日期和奖励数量保留为可编辑文字。
逐件留存 AI 高清原件，嵌入智能对象后只做定位和等比缩小，禁止脚本改图。
在空白文档独立核对每件的缩放结果，再用原尺寸散图按原位 1:1 复拼。
用本机 Photoshop 重开母版、直缩核对稿和复拼版，保存报告与预览。
将两份成品预览分别以 100% 比例对照原图，记录观察，验收通过后交付。
```

| 交付文件 | 用途 |
| --- | --- |
| `高清智能对象.psd`、`高清散图全集/` | 保留高清原件，供后续排版和修订 |
| `原尺寸切图复拼.psd`、`原尺寸散图全集/` | 核对原位复拼效果，取用实际显示尺寸的 PNG |

原生文字预览单独存放。接续已有 PSD 时，提供原始 PNG 和留档清单，按[直缩核对与导出](game-ai-ui-to-psd/references/scripts.md)检查来源。

只查已有文件能否打开时，可用[单文件验证](game-ai-ui-to-psd/references/scripts.md#本机-photoshop-验证)。

```text
使用 $game-ai-ui-to-psd，只用本机 Photoshop 验证「母版.psd」能否打开。
保留原件，输出验证报告。成功时附整屏预览，失败时说明出错文件和原因。
```

### 按主题逐件重绘

```text
使用 $game-ai-ui-theme-redraw，以「绯庭花廊.png」确定配色、材质和光照，
按「D_大厅/」原散图的用途、按钮状态、透明留白和重心，逐件生成高清母图。
将母图和开发切图分别输出到「绯庭花廊重绘/高清母图/」和「绯庭花廊重绘/开发切图/」。
逐项核对开发切图的相对路径、文件名、扩展名和像素尺寸，保留原目录不动。
```

按原尺寸检查文字和按钮状态，再叠放查看透明边缘、遮挡与位置。换下一个主题时，继续使用同一套原散图。

### 制作或修复 Spine 动画

```text
使用 $game_ai_spine_animate，根据「提灯角色.png」制作循环待机，目标 Spine Runtime 版本见项目配置。
先按双 PSD 流程完成六步验收和交付，核实本机 Photoshop 重开记录和预览，再用同批原尺寸散图和切图坐标绑定。
手抬起时提环跟手，灯身随后摆动，流苏最后收稳。缺件时先补画并重新验收双 PSD。
检查握点、关节接缝、最大摆幅和循环首尾，交付可导入的 Spine JSON、配套贴图和动作预览，
注明使用的编辑器或 Runtime 版本和实际播放结果。
```

新增或替换贴图只用同批 `原尺寸散图全集/` 和解包目录中的 `切图坐标.json`，详见[双 PSD 交接与 Spine 生成](game_ai_spine_animate/references/psd-to-spine.md)。只改动作且不重新交付贴图时，可沿用原工程并对比新旧动作。需要原生 `.spine` 文件时，须用可保存工程的匹配版本编辑器导入并验证。

[返回手册首页](#游戏-ai-技能使用手册)

---

## 客户端

### 安装客户端技能

复制整段给 AI。单分支审查的共享包和 Unity 资源审查的内层目录已写入安装要求。

```text
请直接安装客户端技能。默认安装下面 5 项及指定依赖，不安装其他技能或归档内容。
优先复用本地仓库，没有就从 https://github.com/touchatoms/game_ai_skills.git 获取。
Codex 用 ~/.agents/skills/，Claude Code 用 ~/.claude/skills/。
若我指定了单项或项目路径，按指定范围安装，入口放到对应工具的 skills 目录。
安装下列完整目录，保留配套文件。
- game_ai_openspec_apply
- game_ai_review_version_evidence
- game_ai_review_branch_history
- game_ai_h5_project_migration_check
- game_ai_unity_resource_audit/unity-resource-audit（仅安装内层目录，目标名 unity-resource-audit）
仅当安装 game_ai_review_branch_history 时，另装完整的 game_ai_review_shared 到
${CODEX_HOME:-$HOME/.codex}/skills/game_ai_review_shared/，确认 WORKFLOW.md、references 和 scripts 可读。
先检查同名目录和链接，已有相同版本就复用，遇到本地修改不要覆盖。
逐项核对 SKILL.md 的 name、配套文件和依赖，检查 AI 是否能发现各入口。
报告安装路径、加载情况和缺失的运行工具。只做安装检查，不改业务工程，不执行迁移或审查。
```

| 想做什么 | 技能原文 | 需要提供 |
| --- | --- | --- |
| [生成 OpenSpec 或制作引擎界面](#生成-openspec-或制作引擎界面) | [game_ai_openspec_apply](game_ai_openspec_apply/SKILL.md) | 需求或已有 change，制作界面时另附下方四项输入 |
| [对比两个版本](#对比两个版本) | [game_ai_review_version_evidence](game_ai_review_version_evidence/SKILL.md) | MR 链接或目标与基线提交、评审资料、输出目录 |
| [审查单个分支](#审查单个分支) | [game_ai_review_branch_history](game_ai_review_branch_history/SKILL.md) | 分支和固定提交、评审资料、输出目录 |
| [检查 H5 迁移](#检查-h5-迁移) | [game_ai_h5_project_migration_check](game_ai_h5_project_migration_check/SKILL.md) | 实施或只读审查、相关仓库和版本信息 |
| [审查 Unity 资源](#审查-unity-资源) | [unity-resource-audit](game_ai_unity_resource_audit/unity-resource-audit/SKILL.md) | 工程、待查目录、引用范围、绑定脚本目录 |

### 生成 OpenSpec 或制作引擎界面

```text
使用 $game_ai_openspec_apply，把 docs/签到需求.docx、docs/客户端设计.md 和 docs/接口.md
整理成一个 OpenSpec change，生成 proposal、design、specs、tasks 和 analysis，列出待确认问题。
然后在同一 change 下执行 UIApply，制作 Unity 签到界面。
设计效果图路径：design/签到活动.png
UI 资源路径：ui-assets/签到活动/原尺寸散图全集/
Prefab 保存路径：Assets/Res/Prefab/Activity/SignInPanel.prefab
Prefab 资源命名：SignInPanel
复用现有窗口框架，核对节点绑定、运行效果和截图，交付 UI 契约及验收记录。
```

- **只做方案**时保留前两行即可。也可直接粘贴需求文字。方案验证用 OpenSpec CLI，提取 `.docx` 需要 Python 3。
- **只做界面**时指定已有 change，提供效果图、UI 资源、主产物路径和产物名称。名称应与主文件去掉扩展名后的文件名一致。使用最终尺寸散图，按效果图、坐标清单和复拼预览核对层序与位置。
- **联合执行**时复用同一 change。四项制作输入不全可先完成方案，缺少编辑器或运行环境的验收项标为待验证。UIApply 由此技能执行，不会自动注册 `/opsx:ui-apply`。

按目标引擎替换示例里的主产物路径和名称。Studio 项目还需核对导出规则及运行时加载路径。

| 工程 | 主产物保存路径示例 | 产物名称 |
| --- | --- | --- |
| Unity UGUI | `Assets/Res/Prefab/Activity/SignInPanel.prefab` | `SignInPanel` |
| Cocos Creator | `assets/activity/prefabs/SignInPanel.prefab` | `SignInPanel` |
| Cocos2d-lua 代码布局 | `src/app/views/SignInPanel.lua` | `SignInPanel` |
| Cocos2d-lua Studio 布局 | `cocosstudio/activity/SignInPanel.csd` | `SignInPanel` |

### 对比两个版本

```text
使用 $game_ai_review_version_evidence，独立审查 /path/to/client 的签到功能，不修改业务代码。
目标 develop_1.9.0，提交 <目标完整 SHA>。基线 master，提交 <基线完整 SHA>。
评审资料在 /path/to/评审资料/1.9.0/。固定技能版本和输入文件的 SHA-256。
分别列出本次新增、历史已有和无法归因的问题，附触发条件、代码位置和核证结果。
在 /path/to/版本审查/ 下新建本轮目录，交付 HTML 阅读入口、证据 ZIP 及 SHA-256 校验文件。
```

也可给出 MR 链接，让 AI 固定差异版本。续审旧报告时复用原先冻结的技能及工具。

### 审查单个分支

```text
使用 $game_ai_review_branch_history，审查 /path/to/client 的 master 分支，固定到 <完整 SHA>。
依据 /path/to/评审资料/master/ 检查当前仍存在的功能缺陷和需求遗漏，覆盖未改动模块。
本轮没有对照基线，不推断问题引入时间。记录入口、共享工作流和输入文件的 SHA-256。
在 /path/to/分支审查/ 下新建本轮目录，交付报告、证据 ZIP 和校验文件。
```

[game_ai_review_shared](game_ai_review_shared/WORKFLOW.md) 是该入口读取的共享工作流，不单独调用。即使入口装在项目中，也需检查上面指定的共享包路径。

### 检查 H5 迁移

```text
使用 $game_ai_h5_project_migration_check，只读审查 Cocos Creator H5 项目的迁移结果。
目标仓库 /path/to/h5newgame_client_wheel，工具仓库 /path/to/tools_h5。
核对客户端和工具仓库的全部迁移变更，重点检查平台参数、资源路径与启动流程。
按影响排序，只列不通过、未完成和未验证项，附文件位置与依据。不修改或提交文件。
```

需要 AI 执行迁移时，明确要求“实施迁移”，并提供**源仓库、源分支、目标仓库、版本号**。实施会生成本地提交，不推送远端。Jenkins、打包发布和真机验收不在默认范围内。

### 审查 Unity 资源

```text
使用 $unity-resource-audit，审查 /path/to/client 工程的 Assets/Res/Activity 目录。
引用检索范围用 global，绑定脚本在 Assets/Scripts/Activity。
排查材质和贴图断链、脚本节点路径、组件绑定及动态加载线索，标出未覆盖的资源。
将 resource-audit.html 和 audit.json 输出到工程外的新目录 /path/to/reports/activity-audit/。
只列候选和证据，不删除资源。
```

- `global` 从全工程查找对目标资源的引用。`local` 只检索目标目录及其子目录，不能据此断定资源在全项目闲置。
- 完整扫描要接入 [unity-prefab-parser MCP](https://github.com/luckynee/unity-prefab-parser-mcp)，核对 Node、服务目录及 Python 环境。只有静态检索结果时，单独注明 MCP 未验证的部分。

### 客户端归档技能

<details>
<summary>展开 11 个历史入口及参考提示词（默认不安装）</summary>

仅在明确需要旧流程时，先打开对应原文，核对依赖和适用范围，再让 AI 单独安装 `archived/` 下的指定目录。下面的示例用于调用已安装的旧版。

| 旧版技能 | 参考提示词 |
| --- | --- |
| [gameai_analyze_requirement](archived/gameai_analyze_requirement/SKILL.md) | 使用 `$gameai_analyze_requirement`，拆解《七日签到需求.md》，列出功能模块、前后端任务、接口、配置和待确认问题。 |
| [gameai_testcase_generator](archived/gameai_testcase_generator/SKILL.md) | 使用 `$gameai_testcase_generator`，根据《签到需求.md》生成 QA 用例和自测清单，覆盖跨天、断线重连和重复领取，写清步骤与预期。 |
| [gameai_analyze_activity](archived/gameai_analyze_activity/SKILL.md) | 使用 `$gameai_analyze_activity`，分析《捕鱼集卡活动.md》，梳理房间限制、掉落条件、强发库与库存池的关系，列出规则缺口。 |
| [gameai_check_config](archived/gameai_check_config/SKILL.md) | 使用 `$gameai_check_config`，对照《集卡规则.md》检查“活动配置.xlsx”的奖励 ID、权重和库存上限，按表名、行号列出异常。 |
| [gameai_code_review_cocos2d_lua](archived/gameai_code_review_cocos2d_lua/SKILL.md) | 使用 `$gameai_code_review_cocos2d_lua`，只读审查 SignInPanel.lua 的重复领奖、回调判空和事件解绑，给出触发路径与行号。 |
| [gameai_code_review_unity](archived/gameai_code_review_unity/SKILL.md) | 使用 `$gameai_code_review_unity`，审查 SignInPanel.cs 关闭后的异步回调、协程清理和资源释放，附代码位置和复现条件。 |
| [gameai_code_review_cocos_creator](archived/gameai_code_review_cocos_creator/SKILL.md) | 使用 `$gameai_code_review_cocos_creator`，审查 SignInPanel.ts 的节点销毁、监听解绑和 Bundle 加载，列出风险与验证方法。 |
| [gameai_check_release](archived/gameai_check_release/SKILL.md) | 使用 `$gameai_check_release`，依据 release/1.9.0 的热更清单、资源差异和回滚方案，列出上线阻断项和未验证项。 |
| [gameai_check_performance](archived/gameai_check_performance/SKILL.md) | 使用 `$gameai_check_performance`，结合 Profiler 记录和大厅代码分析首次打开签到页的掉帧与内存增长，区分实测结果与推测。 |
| [openspec-ai-review](archived/openspec-ai-review/SKILL.md) | 使用 `$openspec-ai-review target_branch=release/1.2.0 base_branch=master mode=review`，仅按有效需求核查 C# 差异，不发布、不发送消息。 |
| [openspec-ui-apply](archived/openspec-ui-apply/SKILL.md) | 使用 `$openspec-ui-apply`，为当前 Unity change 按 design/签到.png 和 ui-assets/签到/ 制作 Assets/UI/SignInPanel.prefab，名称 SignInPanel，核对绑定并截图验收。 |

旧版 `openspec-ai-review` 仅装在当前工程的 `.codex/skills/openspec-ai-review/`。它默认包含 SVN 提交与飞书发送，单纯审查时务必显式指定 `mode=review`。

</details>

[返回手册首页](#游戏-ai-技能使用手册)

---

## 安装位置

<details>
<summary>查看项目级路径、手动安装和加载排查</summary>

| 工具 | 仅当前项目 | 当前用户 | 调用方式 |
| --- | --- | --- | --- |
| [Codex](https://developers.openai.com/codex/skills/) | `<项目>/.agents/skills/` | `~/.agents/skills/` | `$技能名` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `<项目>/.claude/skills/` | `~/.claude/skills/` | `/技能名` |

1. 获取 [touchatoms/game_ai_skills](https://github.com/touchatoms/game_ai_skills)。可复用本地仓库，或运行 `git clone https://github.com/touchatoms/game_ai_skills.git`。
2. 按所选岗位的清单，把每个技能的**完整目录**复制到上表对应位置，保留 `agents/`、`references/`、`scripts/` 等配套文件。先核对已有目录、符号链接和本地定制，避免覆盖或多套一层目录。
3. 确认 `<安装位置>/<技能名>/SKILL.md` 可读且 `name` 与调用名一致，按所选技能的要求核对依赖。在目标工程重新打开 AI 会话，检查入口是否出现在列表中。分别记录目录已安装、入口已加载和实际任务已验证的状态。

</details>

## 团队协作与贡献

### AI 如何选择技能

- 按岗位表和用户要交付的结果选择入口。交付图像、PSD 或动画时用美术区。交付引擎内的 Prefab、Lua 布局或 OpenSpec 方案时用客户端区。涉及两种交付时按阶段分别执行和验收。
- 需求转方案、生成 proposal / design / specs、UIApply 和联合制作统一由 `game_ai_openspec_apply` 承接。历史项目明确要求旧流程时，按[客户端归档技能](#客户端归档技能)的任务和引擎选择。
- 需要项目自动加载这些规则时，可在目标项目现有的 `AGENTS.md` 中按需合入选择规则，保留原有指令。技能仍需单独安装。

### 贡献固定流程

新增、更新或发布技能时，一组相关改动使用同一个功能分支和 PR。复用已有进度和仍然有效的验证。

| 步骤 | 操作 | 完成依据 |
| --- | --- | --- |
| 1. 确定范围 | 核实来源、入口名称、依赖、改动文件和已有分支、PR、进行中的工作 | 明确本次文件与可复用内容 |
| 2. 更新内容 | 同步技能、必要依赖、岗位清单和参考提示词 | 目录、入口名、示例和引用一致 |
| 3. 验证 | 文档核对内容、路径、链接并运行 `git diff --check`。脚本或流程有改动时运行相关测试 | 记录实测结果和未执行项 |
| 4. 提交 PR | 经授权提交到开发者 Fork 的功能分支，创建或更新原 PR | 核对远端文件、方向和差异，交付 PR 链接 |
| 5. 审核与使用 | 维护者审核合并，按需单独安装和验证调用 | 分别报告合并、安装、验证状态 |

**Git 权限以当前会话为准。** 提交、推送需要明确授权操作和范围，合并、变基、部署、删除分支另行确认。同一范围已有授权时不重复询问。下方模板仅供复制，文档本身不授予写权限。

<details>
<summary>展开命名规范、Fork 与 PR 操作、异常处理和贡献提示词</summary>

#### 命名与验证

- 新入口使用 `game_ai_` 前缀，`SKILL.md` 顶部 YAML 写明 `name` 和包含触发场景的 `description`。说明依赖、配置和交付边界。
- 更新前核对既定名称和替代关系，沿用已有入口名，不恢复被替代的旧名或批量改名。共享依赖只带实际所需的部分，避免重复实现。
- 纯文档变更无需重跑无关业务测试。三轮自审、对照实验按明确要求或实际需要安排。上传重试复用已有提交和有效验证。

#### Fork 与 PR

| 角色 | 远程名 | 仓库 |
| --- | --- | --- |
| 维护者 | `origin` | `touchatoms/game_ai_skills` |
| 原贡献流程中的开发者 | `fork` | `long13260070228/game_ai_skills`，其他贡献者使用自己的 Fork |

1. 优先复用已有 Fork、分支和 PR。新任务开始前同步上游，再建功能分支。发布前分别核实所用账号、目标 Fork 和实际写权限，浏览器、GitHub 连接器与终端 Git 的认证相互独立。
2. 按用户选择使用 Git 或网页。批量操作优先使用已配置的 Git。只提交本次文件，核对目录层级，改名或删除时同步处理旧路径。网页工具无法保持目录结构时，说明限制和最少的人工操作。
3. 推送后核对远端内容，创建或更新 `开发者 Fork/功能分支 → touchatoms/game_ai_skills/main` 的 PR。检查目标仓库、基线、源分支和 Files changed，交付链接和维护者待办。
4. 维护者审核差异和验证结果后合并。合并后同步 Fork，确认无遗漏再按授权清理功能分支。

#### 发布异常

- 同一次发布只由一个会话执行。其他会话可只读分析或维护独立文档。
- 认证或网络错误重试后仍复现，先定位原因。终端超时只代表该通道失败，仅切换到已核实可用且符合用户偏好的通道。
- 缺少认证时保留内容、提交和 PR 正文，只请求所选通道所需的认证，恢复后从失败步骤继续。密码和令牌不得写入文档、脚本或 Git URL。

#### 贡献提示词

```text
请按 README.md 的“贡献固定流程”更新 <技能名>，来源 <本地路径或仓库目录>。
本次目标是 <具体改动>。复用现有分支、PR 和仍然有效的验证。
仅修改和验证上述范围，不提交、不推送。完成后列出改动、验证结果和未完成项。
```

需要发起 PR 时，将最后一行换为“授权修改和验证上述内容，提交、推送到我的 Fork 功能分支并创建或更新 PR。交付链接、验证结果和未完成项，不合并、不部署。”

</details>

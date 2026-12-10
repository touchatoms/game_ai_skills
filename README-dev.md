# 开发使用说明

在目标游戏工程中使用以下入口。首次使用先按[安装与调用](README.md#安装与调用)复制完整 Skill 目录。下文用 Codex 的 `$名称` 示范，Claude Code 使用 `/名称`。示例路径和提交号请替换为项目实际值。

| 手头的任务 | 选择的 Skill | 开始前准备 |
| --- | --- | --- |
| 把需求整理成技术方案，或继续制作引擎界面 | [game_ai_openspec_apply](game_ai_openspec_apply/SKILL.md) | 需求文字或文档。制作 UI 时再提供效果图、资源目录、产物路径与名称 |
| 审查待合入版本，区分新增和历史问题 | [game_ai_review_version_evidence](game_ai_review_version_evidence/SKILL.md) | 目标与基线提交、评审资料、输出目录 |
| 盘点一个分支当前仍存在的问题 | [game_ai_review_branch_history](game_ai_review_branch_history/SKILL.md) | 被审提交、评审资料、输出目录。安装时一并配置共享包 |
| 迁移 Cocos Creator H5 项目或检查迁移结果 | [game_ai_h5_project_migration_check](game_ai_h5_project_migration_check/SKILL.md) | 指定迁移实施或只读审查，以及对应仓库 |
| 排查 Unity 资源引用、缺失材质或脚本节点路径 | [unity-resource-audit](game_ai_unity_resource_audit/unity-resource-audit/SKILL.md) | Unity 工程、Assets 下待查目录、引用检索范围及 unity-prefab-parser MCP |

接收美术交付时，用最终尺寸散图作为 UI 资源，用效果图、坐标清单和复拼预览核对位置与层序。交付包内容见[美术使用说明](README-art.md)。

## OpenSpec 方案与 UI 制作

### 需求转 OpenSpec

```text
使用 $game_ai_openspec_apply，把以下资料融合为 OpenSpec change：
需求：/path/to/docs/活动需求.docx
设计：/path/to/docs/客户端设计.md
接口：/path/to/docs/接口文档.md
生成 proposal、design、specs、tasks，并列出待确认问题。
```

也可直接输入需求文字。该入口需要 OpenSpec CLI；提取 `.docx` 时需要 Python 3。

### Unity UI 制作

```text
使用 $game_ai_openspec_apply，以 UIApply 模式为当前 OpenSpec change 制作活动界面。
设计效果图路径：/path/to/design/活动主界面.png
UI 资源路径：/path/to/ui-assets/活动主界面
Prefab 保存路径：Assets/Res/Prefab/Activity/UIActivityWin.prefab
Prefab 资源命名：UIActivityWin
```

四项输入必须明确：效果图和资源须可访问，Prefab 目标路径须合法、可写且与命名一致；制作和验收还需可用的 Unity Editor 或已配置的 Unity 工具。UIApply 是自定义流程，不会自动注册 `/opsx:ui-apply` 命令。

### Cocos Creator 和 Cocos2d-lua UI 制作

使用 `$game_ai_openspec_apply` 指定已有 change，提供设计图路径、UI 资源路径，再按模块填写主产物路径和名称。以下是三个独立调用的输出字段示例。

| 目标模块 | 主产物保存路径示例 | 产物名称 |
| --- | --- | --- |
| Cocos Creator 预制体 | `assets/activity/prefabs/ActivityPanel.prefab` | `ActivityPanel` |
| Cocos2d-lua 代码布局 | `src/app/views/ActivityPanel.lua` | `ActivityPanel` |
| Cocos2d-lua 使用 Studio 布局 | `cocosstudio/activity/ActivityPanel.csd` | `ActivityPanel` |

Studio 项目还需从工程导出规则核对运行时布局及其加载路径。联合流程同样适用于这两个引擎。

### 从需求到 UI 制作

```text
使用 $game_ai_openspec_apply，把需求转为 OpenSpec change 后继续制作 Unity UI。
需求：/path/to/docs/活动需求.docx
设计：/path/to/docs/客户端设计.md
接口：/path/to/docs/接口文档.md
设计效果图路径：/path/to/design/活动主界面.png
UI 资源路径：/path/to/ui-assets/活动主界面
Prefab 保存路径：Assets/Res/Prefab/Activity/UIActivityWin.prefab
Prefab 资源命名：UIActivityWin
```

两个阶段复用同一 change、UI 契约与任务。只要求生成方案时不会执行 UI 制作；缺少制作输入时可先完成方案，UI 任务保留未完成。

## 固定版本综合审查

```text
使用 $game_ai_review_version_evidence，完成独立审查、核证及交付。
仓库：/path/to/client
目标：develop_1.9.0
目标提交：<完整 SHA>
基线：master
基线提交：<完整 SHA>
完整输入：/path/to/评审文档
输出根目录：/path/to/综合审查输出

以指定提交为准，冻结实际 Skill 版本及全部输入文件 SHA-256。
新建本轮独立输出目录，交付一个 HTML 阅读入口、一个证据 ZIP 及 SHA-256 校验文件。
```

该入口替代此前的 `review-version-evidence` 名称。续审或维护旧报告时使用原冻结技能与工具，详见入口说明。

## 固定分支历史审查

```text
使用 $game_ai_review_branch_history，审查指定固定分支现存的问题。
仓库：/path/to/client
被审分支：master
被审提交：<完整 SHA>
完整输入：/path/to/评审文档
输出根目录：/path/to/历史审查输出
本轮为单分支审查，无对照基线；冻结入口、共享工作流及全部输入 SHA-256。
```

## H5 项目迁移审查

```text
使用 $game_ai_h5_project_migration_check，只读审查以下项目的迁移情况。
目标仓库：/path/to/h5newgame_client_wheel
审查范围：客户端及 tools_h5 的迁移相关变更
```

若要求实际迁移，需提供源仓库、源分支、目标仓库和版本号；只读审查可复用已有仓库与提交上下文。默认范围不包含 Jenkins、打包发布及真机验收；迁移实施仅生成本地提交，不提供远端推送。

## Unity 资源审查

安装时复制 `game_ai_unity_resource_audit/unity-resource-audit/` 内层完整目录。目标目录决定查哪些资源，`local` 只检索该目录及子目录中的引用，`global` 会在整个项目中查找对这些资源的引用。

```text
使用 $unity-resource-audit，检查 /path/to/client 工程的 Assets/Res/Activity 目录。
引用检索范围用 global。绑定脚本在 Assets/Scripts/Activity。
输出到工程外的新目录 /path/to/reports/activity-audit。
```

打开 `resource-audit.html` 查看断链、脚本路径不匹配和待核证候选，使用 `audit.json` 追查证据。评估候选资源前，先核对动态加载线索和报告列出的扫描缺口。

# game-ai-skills

面向游戏研发团队的 AI 工作流。按本次任务选择说明文档。

| 使用说明 | 适用任务 |
| --- | --- |
| [开发使用说明](README-dev.md) | 需求转 OpenSpec、Unity 与 Cocos 界面制作、版本和分支审查、H5 迁移、Unity 资源审查 |
| [美术使用说明](README-art.md) | 游戏 UI 组件拆分、可编辑 PSD 与切图交付、[按主题逐件重绘大厅散图](README-art.md#按主题效果图逐件重绘大厅散图)、Spine 动画制作与修复 |

两份说明均提供调用示例。首次使用请先完成下方安装步骤。

## 安装与调用

### 1. 获取仓库

```bash
git clone https://github.com/touchatoms/game_ai_skills.git
cd game_ai_skills
```

只复制需要的 Skill 完整目录，保留其中的 `references/`、`scripts/`、`agents/` 等文件。不要只复制 `SKILL.md`，也不要把整个仓库嵌套成单个 Skill。

### 2. 选择安装位置

| 工具 | 项目内安装 | 用户级安装 |
| --- | --- | --- |
| Codex | `<项目>/.agents/skills/<skill>/` | `~/.agents/skills/<skill>/` |
| Claude Code | `<项目>/.claude/skills/<skill>/` | `~/.claude/skills/<skill>/` |

以上为通用发现目录，分别见 [Codex 官方说明](https://developers.openai.com/codex/skills/) 和 [Claude Code 官方说明](https://code.claude.com/docs/en/skills)。本仓库部分入口另有固定路径要求，见下文。

在仓库根目录执行以下命令，将示例路径替换为目标游戏项目路径。

**Codex 项目内安装**

```bash
mkdir -p /path/to/game-project/.agents/skills
cp -R game_ai_openspec_apply /path/to/game-project/.agents/skills/
```

**Claude Code 项目内安装**

```bash
mkdir -p /path/to/game-project/.claude/skills
cp -R game_ai_openspec_apply /path/to/game-project/.claude/skills/
```

已有同名安装时，先比较本地定制内容和版本，再更新。

### 3. 配置入口名称与依赖

- **功能与 UI 统一入口**：完整安装 `game_ai_openspec_apply` 即可使用方案、UIApply 和联合流程。已有安装升级时更新完整目录，检查本地定制。
- **单分支历史审查**：仓库目录是 `game_ai_review_branch_history`，调用名为 `game_ai_branch_history_review`。其 `SKILL.md` 明确从 `${CODEX_HOME:-$HOME/.codex}/skills/game_ai_review_shared/WORKFLOW.md` 读取依赖。即使入口放在 `.agents/skills/`，也须把完整的 `game_ai_review_shared` 放到上述位置；不能只放在入口旁边便认为可用。
- **H5 项目迁移**：仓库目录已改为 `game_ai_h5_project_migration_check`，但 `SKILL.md` 的 `name` 及 `agents/openai.yaml` 的提示仍是 `gameai_h5_project_migration_check`。当前调用沿用旧名；安装到发现目录时也使用旧名以保持一致。

**单分支历史审查**（首次安装，目标入口目录尚不存在）

```bash
mkdir -p ~/.agents/skills
mkdir -p "${CODEX_HOME:-$HOME/.codex}/skills"
cp -R game_ai_review_branch_history ~/.agents/skills/game_ai_branch_history_review
cp -R game_ai_review_shared "${CODEX_HOME:-$HOME/.codex}/skills/"
```

**H5 项目迁移**（首次安装，目标目录尚不存在）

```bash
mkdir -p ~/.agents/skills
cp -R game_ai_h5_project_migration_check ~/.agents/skills/gameai_h5_project_migration_check
```

### 4. 确认加载并调用

在目标项目启动 AI 工具，确认可用 Skill 列表中出现对应入口，再提供文档、仓库、分支和输出路径等实际输入。以下示例采用 Codex 的 `$skill_name` 写法；Claude Code 使用 `/skill_name`。

若未加载，检查发现目录、`SKILL.md`、入口名称和完整依赖。`AGENTS.md` 可补充团队选择规则，但不能代替安装；按项目需要合并规则，保留项目已有内容。本仓库的 [AGENTS.md](AGENTS.md) 仍含归档 Skill 的路由，使用前按实际安装情况调整。

## 归档 Skill

以下目录保留在 `archived/`，不属于当前主入口。需要复用时，先阅读对应说明并核对依赖及适用范围，再单独安装。

| Skill | 原用途 |
| --- | --- |
| [gameai_analyze_requirement](archived/gameai_analyze_requirement/SKILL.md) | 游戏需求分析与任务拆解 |
| [gameai_testcase_generator](archived/gameai_testcase_generator/SKILL.md) | 测试用例和开发自测清单 |
| [gameai_analyze_activity](archived/gameai_analyze_activity/SKILL.md) | 捕鱼活动需求分析 |
| [gameai_check_config](archived/gameai_check_config/SKILL.md) | 捕鱼活动及奖励配置检查 |
| [gameai_code_review_cocos2d_lua](archived/gameai_code_review_cocos2d_lua/SKILL.md) | Lua / Cocos2d-lua 代码审查 |
| [gameai_code_review_unity](archived/gameai_code_review_unity/SKILL.md) | Unity C# 代码审查 |
| [gameai_code_review_cocos_creator](archived/gameai_code_review_cocos_creator/SKILL.md) | Cocos Creator / Cocos2d 代码审查 |
| [gameai_check_release](archived/gameai_check_release/SKILL.md) | 游戏发版前检查 |
| [gameai_check_performance](archived/gameai_check_performance/SKILL.md) | 游戏性能检查 |

## 贡献与维护

按 [贡献固定流程](CONTRIBUTING.md) 执行：确定范围 → 修改内容与示例 → 验证 → Fork 功能分支提交 PR → 维护者审核合并。同一任务复用已有分支、PR 和仍然有效的验证。

- 新增入口使用 `game_ai_` 前缀；已有名称及替代关系先核对，目录、`name`、调用示例和引用保持一致。
- 每个入口包含 `SKILL.md`，顶部 YAML 声明 `name` 和明确触发场景的 `description`；依赖、配置及交付边界需写清楚。
- 纯文档修改核对内容、路径、引用并运行 `git diff --check`；脚本或工作流行为变化运行相关验证。
- Git 提交、推送须有当前会话对操作和范围的明确授权；合并、变基另需授权。安装与实际调用验证分别记录，不把 PR 创建视为已部署。

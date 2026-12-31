# AI 协作规则

按交付物选择技能，先读本仓库对应的 `SKILL.md` 及所需配套文件。安装时按 [README](README.md) 分岗位处理，只安装所选技能及必要依赖。仅在明确要求旧版时使用 `archived/`。

## 美术

- 拆分 UI 组件用 `game-ai-ui-component-breakdown`，制作双 PSD 和散图或调用本机 Photoshop 验证已有 PSD 用 `game-ai-ui-to-psd`。
- 按主题重绘散图用 `game-ai-ui-theme-redraw`，制作或修复 Spine 动画用 `game_ai_spine_animate`。

## 客户端

- 需求转 OpenSpec、UIApply 或两者联合执行用 `game_ai_openspec_apply`。
- 对比版本或审查 MR 用 `game_ai_review_version_evidence`，审查单个分支用 `game_ai_review_branch_history`，后者依赖 `game_ai_review_shared`。
- H5 项目迁移与审查用 `game_ai_h5_project_migration_check`，Unity 资源审查用 `unity-resource-audit`。

## 仓库维护

新增、更新或发布技能时遵循 [贡献固定流程](README.md#贡献固定流程)，同步对应岗位的安装清单和参考提示词。复用已有分支、PR 和有效验证。Git 写操作以当前会话的明确授权为准。

---
name: unity-resource-audit
description: 使用 unity-prefab-parser MCP 审查 Unity 资源引用及代码组件路径；支持指定目录资源检索、全项目反向引用和动态加载线索排查，输出未使用资源候选与证据报告。
---

# Unity 资源检索审查

使用自动扫描建立事实，再审核上下文与影响。不修改业务资源、代码或导入配置。默认使用统一目录审查入口，输出总 audit.json、resource-audit.html，以及子扫描、原始 MCP 返回与源文件快照。

## 先确认引用检索范围

目标路径只确定待审资源集合，不能据此推断引用来源范围。目录审查或独立未使用资源检索前，必须明确选择 local 或 global。用户已明确选择时沿用；仅提供路径时必须先询问并等待回答，不默认全局，也不开始引用扫描。

例如只提供 `D:\WorkSpace\ff3d_client\Assets\Res\Prefab\DivineForge` 时询问：“本次是局部审核（仅检索 DivineForge 及子目录内的引用），还是全局审核（检索整个项目中引用 DivineForge 资源的文件）？”

- **local 局部**：待审资源和引用来源都限于目标目录及子目录。目录外 prefab 引用目录内 UI sprite，不参与局部使用判定；目录外代码、配置的路径、名称和动态加载线索也不参与。code-root 仅用于绑定脚本审核，不扩大局部反向检索范围。候选只能称“局部范围内未发现引用或动态加载线索”，不能判为全项目未使用。
- **global 全局**：待审资源仍限于目标目录；反向检索遍历项目内各目录，包括目录外 prefab、脚本及配置对目标资源的引用。项目外链接、不可读或二进制来源列为覆盖缺口。

范围控制的是“谁引用目标资源”的反向检索。目标资源向外引用的依赖、项目 GUID 元数据索引及已确认绑定脚本仍可用于缺失项和节点路径核对；这些核对不构成局部模式下的外部使用证据。

统一入口和独立检索 CLI 必须传入 `--scope local` 或 `--scope global`，补扫沿用已选范围。JSON 与 HTML 记录 scope 和 reference_roots，候选结论限定于所选范围。

## 扫描入口

目录资源审查默认必须同时完成 MCP 资源扫描、所选范围反向引用和动态加载检索、绑定脚本节点及组件路径审核，不能只选其中一项。仅当用户明确只要独立词法检索时才使用[未使用资源检索](references/unused-resources.md)入口。

```powershell
uv run --with pyyaml python <skill目录>/scripts/audit_directory.py --scope <local或global> --project <项目根目录> --target <Assets下目标目录> --out <项目外新目录> --code-root <实际绑定脚本目录> --bindings <经语义复核的绑定JSON>
```

统一入口枚举目标目录内符合所选资源类型的每个非 meta 文件；meta 作为 GUID 和导入配置证据参与反查。引用扫描已通过 MCP 处理的资源复用原始调用，其他资源逐个提交 MCP。二进制或不支持格式的失败必须出现在全量处理清单和覆盖缺口，不能把“已提交”写成“已解析”。局部文本反查只遍历目标目录及子目录；全局文本反查遍历项目内各目录及根目录文件，排除 .git、.svn、.hg 版本库内部数据。目录外项目脚本位于其他根时显式传入其共同项目内代码目录用于绑定审核。名称和路径命中只算动态加载线索；需人工审核加载 API、配置映射及拼接路径后才可确认动态加载。

总报告必须包含：资源或材质缺失项、脚本节点路径或组件不匹配项、所选范围内未发现引用或动态加载线索的待核证候选、待确认的问题及影响结论的覆盖缺口。脚本绑定审核未完成时明确标识，不得给出“路径全部匹配”的结论。引用与路径子报告继续采用 v2 门禁；统一 JSON 使用独立 mode=unified-directory-resource-audit，不传给 v2 render_report.py。

### 按资源类型扫描和输出

报告排除 `Assets/Art/AmplifyShaderEditor` 及其子目录的资源、问题和明细证据。该目录提供的引用仍参与使用判定。全量反向引用、动态加载线索和候选排除依据保存在原始 `usage/raw/usage-scan.json`。完整引用审核证据保留在子扫描的原始文件中，统一入口的 v2 原始审核 JSON 位于 `references/raw/audit.json`，可配合 `--scan <输出目录>/references` 校验。

统一入口可指定 `--resource-type prefab`、`--resource-type material` 或 `--resource-type texture`。重复参数可组合扫描，例如 `--resource-type material --resource-type texture`。省略参数时审查目录内全部资源。包含 Prefab 的扫描需要 `--code-root`，单扫 Material 或纹理时可省略。

类型只筛选待审资源。反向检索按 `--scope` 查找所有适用来源，因此 Material 可以作为纹理的引用证据，Prefab 可以作为 Material 的引用证据。校验所选资源的依赖时仍可读取其他类型的依赖文件。报告记录本轮选择的类型。

| 类型 | 检查内容 |
| --- | --- |
| Prefab | 资源引用断链、绑定脚本查询路径和组件是否匹配、静态引用和代码动态加载 |
| Material | Shader 丢失、贴图引用断链、静态引用和代码动态加载。可选贴图槽为空属于合法配置 |
| 纹理 | 静态引用和代码动态加载 |

总报告只展示问题与待确认项，并按类型归类。MCP 文件处理清单保存在 `raw/mcp-inventory.json`。有已核证冗余资源时，单独生成 `usage/redundant-resources.json`。

只有全局审核可确认冗余。先检查候选的全项目反向引用、加载入口、配置映射、拼接路径及相关覆盖缺口，确认没有引用和动态加载后，用 `--usage-review <JSON>` 传入以资源相对路径为键、逐项复核证据说明为值的对象。CLI 在新输出目录重扫并校验条目仍属于无引用、无线索、无保护的候选。局部审核和证据不足的条目保留待核证。冗余标记仅用于报告。

下述 scan.py 为底层引用扫描入口，可用于补扫或复核；单独运行不能代替完整目录审查。

确认包含 Assets、ProjectSettings 的项目及目标目录/资源。仅在无法确定时询问。输出须为项目外的新目录，不覆盖旧扫描。阅读 [判定规则](references/review-rules.md) 和 [数据契约](references/report-schema.md)。

```powershell
uv run --with pyyaml python <skill目录>/scripts/scan.py --project <项目根目录> --target <Assets下相对路径> --out <项目外新输出目录> --code-root <项目内代码目录绝对路径> --bindings <绑定JSON>
```

已安装 PyYAML 时可直接运行 python。--code-root 支持 Assets/Scripts、Game/Scripts 等项目内目录。必须先定位目标资源实际绑定的脚本及加载入口，显式指定对应代码范围；无法确定关联时说明缺口。--code-root 可省略，默认只搜索目标目录（目标为文件时搜索其父目录）；--bindings 可省略，此时代码查找候选保持待核证。不要把未提供代码范围理解为全项目已扫描。

扫描器通过 scripts/mcp_bridge.mjs 调用真实 MCP SDK，默认 --node D:/Nodejs/node.exe，--server D:/WorkSpace/unity-prefab-parser-mcp，均可覆盖。SDK 从服务器安装目录加载，不额外安装 Node 包。文件系统确定枚举范围，MCP 执行 init_unity_project 和逐文件 parse_unity_file。完整原始返回保存到 raw；文本原文独立建 GUID 索引、对象/节点表与依赖链。

--static-only 仅用于工具不可用时的降级及测试；不得把它的结果声称为 MCP 已解析。工具失败、超时、截断、缺包和无法还原的 Variant/嵌套实例进入覆盖缺口。扫描持续较长时及时向用户报告进度，不因 CLI 未返回就声称成功。

## 自动核对范围及人工补查

- 自动识别完整元数据索引下的 GUID 断链、重复 GUID、可证明的文本对象 fileID 断链，递归扫描支持的文本依赖。内置/空引用不当作缺陷；导入子资源和 Prefab 特殊来源 ID 保留待核证。
- 支持文本 prefab、unity、asset、mat、controller、anim 等；二进制、未知导入器及包缺失列覆盖缺口。外部导入子资源不能用原文没有 fileID 判坏。
- Variant/嵌套资源尚未合成最终实例，代码路径不得对这些实例自动定错。补查基底、覆盖和有效实例；必要时使用项目对应版本 Editor 核证。
- 代码候选提取是词法搜索，自动核证仅支持经语义复核、明确绑定的 Transform.Find 字面量及后续 GetComponent 常见内置类型；其他 API、Lua 包装、注释/条件编译和动态行为须人工核证，不能宣称完整语义覆盖。
- 确认 API、加载映射、接收者、触发时序及继承关系后才能提供绑定，格式与责任边界见数据契约。扫描配置是显式审查断言，不会自动证明变量运行时一定指向该实例。
- 无绑定或映射歧义保留 pending，不将资源名相似视为关联。Transform.Find 能查非活动子节点，不能套用 GameObject.Find 的活动状态限制。

确定问题逐项审核实际影响、触发条件、合理反证及修复建议。扫描器生成的通用影响/建议是草稿，交付前根据业务上下文改写；闭环不足的改为 needs-verification。对 model 补查结论使用 scan.json 中已有结构化证据，缺少证据时先补采再出结论，不编造行号。

## 证据与报告门禁

按契约编辑 audit.json，保留 scan_id、覆盖率和覆盖缺口。原始 scan.json 不手改统计；需要补扫或复核映射时使用新目录重跑。证据字段必须引用采集到的完整证据对象。

```powershell
python <skill目录>/scripts/render_report.py --input <输出目录>/audit.json --scan <输出目录> --output <输出目录>/resource-audit.html
```

校验器核对证据编号、来源、行号、片段、文件 SHA-256、MCP 调用编号/参数/返回摘要、实时源文件及元数据清单，拒绝失效快照和伪造覆盖率。它验证证据一致性，不替代业务语义判断，也不提供对恶意同时重写全部清单的密码学信任。

覆盖率分资源原文、MCP 解析、引用核对和代码候选核证；没有候选时比率为 null，不写 100%。依赖数量与初始目标范围一并显示，未解决项不得写成全部通过。

检查 HTML 与 JSON 数量一致，抽核引用及代码路径证据。使用可用浏览器预览，无条件预览时说明。最终链接 HTML/JSON，说明主要缺口与人工审核状态。

## 回归验证

运行 `uv run --with pyyaml python -B -m unittest discover -s <skill目录>/tests -v`。随 Skill 的 tests/UnityFixture 是带故意缺陷的最小文本 Unity 项目，仅用于测试；不要对它自动修复。测试生成器及真实 MCP 验证方法见 [验证说明](references/validation.md)。静态和 MCP 测试通过不代表 Editor 导入或运行时验证通过。

## 绑定脚本与节点路径必审

资源审查必须同时审核实际绑定脚本中的节点查找，不能以引用扫描通过代替脚本审核。先检索资源完整路径、加载注册、序列化组件 m_Script、热更行为绑定和列表模板来源，沿加载/实例化/赋值链确定资源与脚本关系；资源名或类名相似只可作为检索线索。

逐条追踪查找接收者：从实例根、局部 Transform 赋值、嵌套 Find、列表回调对象及克隆模板推导查找起点，并核对执行时序。对确认语义为 Transform.Find 的调用，提供精确调用行与接收者 fileID 的 bindings 重扫；Game/Scripts 等 Assets 外代码也必须纳入。嵌套/Variant 不能使用未合成的节点表证明路径错误。

所有绑定脚本中的 Find、GetComponent 及框架查找包装均须纳入人工审核清单。逐项保留脚本行、资源映射证据、查找起点、路径表达式、实际节点路径和组件要求；支持自动核证的调用在 scan.code_candidates 中保留 resource、root_file_id、resolved_path、mapping_evidence_id 和 path_match。其他调用在原始扫描证据中保留为待核证，报告展示审核状态、覆盖缺口和已发现的问题。需要补采证据时重扫，不手工伪造 scan 证据。

只有确认接收者、调用语义、资源有效层级和路径完全相符，才可判定路径匹配；节点存在后继续检查 GetComponent 的实际组件与继承关系。缺失路径、组件缺失分别报告，无法证明映射或运行态变化的调用保留 pending。交付必须说明绑定脚本审核是否完成及未解决范围。

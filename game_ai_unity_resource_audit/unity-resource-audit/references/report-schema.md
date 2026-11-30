# v2 扫描与报告契约

## 统一目录报告

`audit_directory.py` 输出的顶层 `audit.json` 使用独立 `schema_version=1, mode=unified-directory-resource-audit`。其中 `missing_resources_or_materials`、`script_path_mismatches`、`no_reference_or_dynamic_load_candidates` 分别保存引用缺陷、脚本路径或组件缺陷、无引用和动态加载线索候选。全量引用、加载线索和排除依据保存在原始 `usage/raw/usage-scan.json`。每个非 meta 目标的 MCP 状态与原始证据位置保存在 `raw/mcp-inventory.json`。`script_review_applicable` 和 `script_review_complete` 记录脚本审核状态。逐条调用证据保留在原始 `references/scan.json`；适用且审核未完成时，报告通过覆盖缺口说明待核证范围。

`references/scan.json`、`references/raw/audit.json` 保持下述 v2 契约及证据校验；`usage/unused-resources.json` 保持独立词法检索契约。总报告不伪装成 v2，不传入其校验器。总入口发布前重新校验引用证据与使用检索的实时文件摘要；MCP 失败和截断均保留在覆盖缺口。MCP 成功计数仅表示解析返回成功，不等价于已确认动态加载或完成运行态审核。

scan.json 是扫描事实清单：schema_version=2、scan_id、project、files、metadata_inventory、targets、resources、references、code_candidates、nodes、calls、evidence、coverage_gaps。files 按项目相对路径索引，含 absolute、snapshot、sha256；节点用 resource+file_id 标识，path 仅展示。所有已读文件均保存字节 SHA-256，包括 Git 项目的未提交内容。

audit.json 继承 schema_version、scan_id、project、coverage、coverage_gaps，另有非空文本 version、generated_at、scope 和 findings 数组。coverage 由 audit_core.coverage(scan) 计算，不能自由填写。findings 的 id 唯一，status 为 confirmed/needs-verification，severity 为 critical/high/medium/low，category 为 missing-reference/code-path/missing-component/guid-conflict/other。title/resource/node/location/expected/actual/trigger_impact/suggestion 均为非空字符串。

每个 finding.evidence 是非空对象数组，对象必须与 scan.evidence[id] 完全相同：

```json
{"id":"E1","file":"Assets/UI.prefab","sha256":"64位摘要","line_start":10,"line_end":10,"snippet":"原文逐行片段","guid":null,"file_id":"11","field":"m_Material","call_id":"M2"}
```

guid/file_id/field 无适用值时为 null；原文证据不一定有 MCP 调用，call_id 可 null。MCP 失败调用仍可引用，但只说明调用失败，不证明解析成功。MCP 调用记录包含 id/name/arguments/status/raw/sha256。证据文件必须位于扫描输出内；拒绝越界路径。validate_report 将同时对比实时源文件和扫描快照，源文件或元数据清单变化后必须重新扫描。

coverage 字段：resources/raw_success/raw_failed 为递归资源原文采集情况；targets/parsed/failed/truncated 为 MCP 支持的初始及依赖目标解析状态；references/references_checked/references_unverified 为对象引用核对情况；code_candidates/code_verified/code_pending 为选定代码范围的词法候选核证情况。null/builtin 算已分类，导入子资源未知不算已核证。parse_rate=parsed/targets，code_rate=code_verified/code_candidates，零分母为 null。MCP 成功不等于有效 Variant 实例已合成，引用数不等于运行时依赖数。

## 绑定配置

绑定只允许复核过的明确调用点，每条必须提供精确代码行号，避免一个变量在不同作用域或分支映射到不同实例。以下对象组成 JSON 数组：

```json
{
  "code":"Assets/Scripts/Panel.cs", "line":20,
  "receiver":"root", "api":"Transform.Find", "semantic_reviewed":true,
  "resource":"Assets/UI/Panel.prefab", "root_file_id":"1234",
  "mapping_file":"Assets/Scripts/Panel.cs", "mapping_line":12
}
```

mapping_file/line 指向证明接收者与资源绑定的源码证据（加载、实例化或序列化赋值），不是随意填写变量声明。先核对包装方法、作用域、条件编译、注释、动态改名换父节点及执行顺序，再设 semantic_reviewed=true。样例工程中的映射为测试显式前提，不代表生产映射推断能力。无法证明时不提供绑定；待验证候选仍计入分母。

版本 1 的自由文本 evidence/coverage 不再接受；必须重扫生成 v2。扫描器的审查草稿可调整标题、影响、建议、状态和严重度；不得修改采集统计冒充更高覆盖率。

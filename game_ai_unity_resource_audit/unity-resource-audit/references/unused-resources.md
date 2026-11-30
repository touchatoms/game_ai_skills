# 目录未使用资源检索

完整目录审查使用 `scripts/audit_directory.py`，它将本检索作为所选范围的反向引用子步骤，并同时执行 MCP 扫描与绑定脚本审核。下述命令只用于用户明确要求的独立词法检索。执行前按 SKILL.md 确认 local 或 global；code-root 不扩大 local 的反向检索范围。

```powershell
python <skill目录>/scripts/unused_resources.py --scope <local或global> --project <Unity项目根目录> --target Assets/Res/目标目录 --out <项目外新输出目录>
```

默认枚举目标目录全部非 meta 文件。可重复传入 `--resource-type prefab`、`--resource-type material` 或 `--resource-type texture` 筛选待审资源。引用来源仍由 scope 决定。工具，从所选范围的支持文本中反查 GUID，并保守检索完整路径、去扩展路径、Resources 相对路径及名称线索。local 只检索目标目录及子目录；global 遍历项目内各目录及根目录文件（排除 .git、.svn、.hg 版本库内部数据），包含 Game、Packages、Library/PackageCache 和自定义目录。文件夹 GUID 引用保护其目录后代；互相引用的孤岛不列入无引用候选，此模式不计算从构建入口的可达性。JSON 与 HTML 显示 scope 和 reference_roots；局部候选不能推断全项目未使用。

状态为 referenced（外部 GUID 引用）、dynamic-or-config-hint（路径/名称线索）、protected（特殊目录、代码、AssetBundle 标记或元数据歧义）、unused-candidate（上述均未命中）。名称线索只是排除候选的保守证据，不等同于动态加载已证实。Resources、StreamingAssets、Editor、Plugins、Gizmos 自动保护。Addressables 配置内 GUID 可被反查，但远程 catalog、自定义地址与标签语义仍需补查。

输出 `unused-resources.json`（候选、覆盖统计和缺口）、`unused-resources.csv`（候选路径/GUID/大小/状态）、`unused-resources.html`（候选及覆盖缺口）。原始 `raw/usage-scan.json` 保留全量清单、候选排除依据、引用证据、加载调用行及文件摘要。这是独立 schema_version=1、mode=unused-resource-search 契约，不传给原有 v2 render_report.py。结束前复核源文件摘要及文件清单，变化则失败并需新目录重跑。

交付名称使用“未发现引用与动态加载线索的资源候选”，状态 needs-verification。人工复核项目包装 API、路径拼接、配置表、反射、平台条件、远程资源和二进制依赖后才能进一步定性。工具不删除资源。未知/二进制引用来源、缺包与未解析动态行为不能视为已覆盖；全量文件摘要不代表全量语义解析。原始快照与实时源文件可用于复核，但此独立 HTML 没有原 v2 报告的重渲染证据校验门禁。

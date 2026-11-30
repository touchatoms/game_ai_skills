# 验证方法与边界

统一入口新增测试覆盖：目录全部资源 MCP 提交、MCP 不支持文件保留失败证据、Game 加载线索排除候选、缺失/路径不匹配/未引用分类，以及脚本 pending 不冒充审核完成。2026-11-16 使用生成的最小工程对统一入口进行了真实本地 MCP 验证：目录 7 文件均进入处理清单，5 成功、2 未核证；报告包含 2 项脚本节点/组件不匹配。该结果不代表生产项目或 Editor 验证通过。

## 自动测试

`uv run --with pyyaml python -B -m unittest discover -s <skill>/tests -v`

测试用 fixture_project.py 在临时目录创建最小 Unity 文本工程；测试结束删除临时工程。测试覆盖材质 GUID 断链、材质→纹理断链、合法空引用、非活动节点 Transform.Find、路径缺失、组件缺失、重名节点、动态路径和 Variant 不冒充有效实例，以及伪造证据/行号/覆盖率、源文件/快照/MCP 原文变化、元数据清单新增、缺包、二进制目标和桥接失败。

随 Skill 保存的 tests/UnityFixture 可用于真实 MCP 与 Editor 验证。它含故意损坏的引用，勿用于生产。FixtureLookup.root 的代码绑定是测试给定前提，映射不由扫描器推断。生成器用于静态测试，随附 Editor 核证代码独立保存在工程 Assets/Editor。

## 真实 MCP

使用新输出目录运行 scan.py，project 指向 tests/UnityFixture，target 为 Assets/Fixtures，code-root 为该目录，bindings 指向工程根 bindings.json。必须保留 init/parse 的原始结果，确认调用为真实 MCP 而不是 mock。预期目标 5、成功 5、确定引用缺陷 2、路径缺陷 1、组件缺陷 1；4 个绑定候选中 3 个核证、动态路径 1 个 pending。Variant 特殊来源引用仍 pending，不由 MCP 返回成功推断有效结构已合成。

## Unity Editor（可选核证，单独记录状态）

将 tests/UnityFixture 复制到独立临时目录，使用 ProjectVersion.txt 对应或兼容的 Unity 版本打开并导入。Editor 会写 Library、自动生成目录/meta、可能迁移序列化数据，因此不要直接打开作为静态基线的原工程。

运行 Unity 的 batchmode，使用 `-quit -projectPath <副本> -executeMethod AuditFixtureValidation.Run -logFile <日志>`。要求日志出现 AUDIT_FIXTURE_EDITOR_PASS 且副本生成 editor-validation.json。异常、导入/编译错误或无成功标记均不是通过；不要只看退出码。脚本检查导入后的基底、非活动节点查找、缺路径/组件、重复节点、缺材质/纹理和 Variant 有效覆盖。

当前环境已验证静态测试及真实 MCP；未发现已安装 Unity Editor，因此 Editor 验证未执行，不能声称导入或运行时验证通过。Editor 测试入口本身需在目标 Unity 版本首次运行后核验。

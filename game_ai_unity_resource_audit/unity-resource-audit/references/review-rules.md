# 判定规则

## 引用

- 保留引用原始 fileID/guid/type、所属节点组件、字段及源文件行号。fileID=0 通常是合法空值；仅有必填契约或实际代码使用证据时才报问题。Image 默认材质、可选纹理、未使用 Shader 属性可为空。
- 非零 GUID 查不到先确认索引覆盖 Assets、嵌入包与已解析 Packages 资源；排除 Unity 内置/特殊 GUID。缺包或缓存不全标覆盖缺口。重复 GUID 单列冲突，不能任意选一个目标。
- GUID 命中但文件不存在是断链；材质存在仍需继续检查纹理和 Shader。不要以解析器 Unknown 名称证明 Missing Script；核对 m_Script 的目标与类型。
- 同文件 fileID 对照对象表，区分 stripped instance 与 prefab source。外部 fileID 可能指向 importer 生成的 Sprite/模型子资源；原文无 ID 不足以判丢失，需 meta/importer 或可用 Editor 证据，否则待验证。
- 不把静态引用存在推断为平台打包正确、Shader 编译成功或运行时显示正常。二进制解析失败不等于资源损坏。

## 代码

- 先证明代码对应哪个资源及查找起点，不能只因文件名相近建立关联。
- Transform.Find 以接收者为相对根，单名称一般仅直接子节点，带斜杠按层级匹配；不要默认从 Prefab 根开始。GameObject.Find 属场景查找且受活动状态限制，需要场景上下文。
- GetComponent 查当前对象；GetComponentInChildren/Parent 的搜索范围、includeInactive 分别核对。组件接口及继承关系按真实类型判断，不能只比较字符串名称。
- 扩展方法、Lua 或框架 Find 先读实现：是否递归、补前缀、包含根、缓存。保持大小写，保留重名节点及顺序，不按名称去重。
- 常量路径可以求值，动态/条件加载多个 prefab、重名歧义、运行时创建改名换父节点必须考虑触发时序。无法静态确定时单列待验证。
- 路径不存在和节点存在但组件缺失分别报告。记录代码路径/行号、接收者、路径表达式、解析路径、节点及组件、加载绑定证据。

## 结论

confirmed 为证据闭环缺陷；needs-verification 为疑似或依赖运行态；coverage_gaps 为未扫/解析失败/截断/缺包/无法合成实例。不要混计。

严重度按实际影响：critical 广泛阻断且触发明确，high 功能或界面阻断，medium 局部显示交互异常，low 影响有限。相同根因可合并但保留所有受影响位置。

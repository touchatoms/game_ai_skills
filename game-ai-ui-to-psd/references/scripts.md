# 随附工具

以下命令中的 SKILL 指向本技能目录。使用项目临时目录保存布局、工作文件和测试结果，原图及已交付版本不覆盖。

## 将已定位的素材拼成 PSD

scripts/assemble.py 依赖 Python 标准库。它生成 Photoshop 可执行的 JSX，将原始高清 PNG 置入为嵌入式智能对象，支持透明 PNG 和单行、单字体的原生文字。布局 JSON 示例：

```json
{
  "canvas": [1080, 1920],
  "layers": [
    {"group": "背景", "name": "乐园夜景", "file": "art/scene.png", "box": [0,0,1080,1920]},
    {"group": "按钮", "name": "领取底板", "file": "art/button.png", "box": [410,950,260,90]},
    {"group": "文字", "name": "领取文案", "text": "领取", "font": "STSongti-SC-Bold", "size": 32, "color": "FFF3D3", "box": [507,974,65,33]}
  ]
}
```

box 为画布左上坐标和可见宽高。图层按从后到前排列，分组连续书写。file 相对布局文件解析。图像在目标框中默认等比居中，明确拉伸时增加 `"fit":"stretch"`。文字框描述目标字形，脚本据此调整字号与水平缩放，务必核对字体字形；差异过大时换用更合适的已安装字体。font 使用 PostScript 名。PSD 设为 72 ppi，使字号换算直接对应像素。

```sh
python3 "$SKILL/scripts/assemble.py" layout.json 高清智能对象.psd build.jsx
```

在 Photoshop 的「文件 → 脚本 → 浏览」执行生成的 JSX；自动化可用时直接调用实际安装的 Photoshop 执行。脚本保存新 PSD 并关闭自己打开的文档。生成后在 Photoshop 中重新打开、检查嵌入原件分辨率、文字可编辑性及参考图对齐效果，按需另存校准版。没有 Photoshop 时可使用支持嵌入 PNG 智能对象和 PSD 原生文字的实现，验证文字图层类型和重开效果，勿将文字 PNG 当作可编辑文字交付。

## 按最终尺寸导出并校验

scripts/delivery.py 使用 Python、Pillow、NumPy、psd-tools 1.27.x。缺少库时可在任务临时虚拟环境安装 `psd-tools>=1.27,<2`、`Pillow`、`numpy`。读取带合成预览的 8 位 RGB PSD，使用 Photoshop 保存的智能对象、像素层与文字层渲染缓存。完整交付会比对嵌入 PNG 与拆图原件的 SHA-256。特殊混合、蒙版或图层效果需用 Photoshop 隔离导出最终尺寸 PNG，再按清单复拼；交付包中保留校准后的智能对象母版。依赖背景的混合或调整效果需选择能保留外观的合并边界，并记录映射。

```sh
python3 "$SKILL/scripts/delivery.py" list 高清智能对象.psd
python3 "$SKILL/scripts/delivery.py" export 高清智能对象.psd deliver-v1 --categories categories.json --components "素材" --notes "拆解说明.md"
```

完整交付时，`--components` 指向逐件生成的 PNG 原件目录，`--notes` 指向本轮拆解说明。导出器将两者写入交付目录顶层的 `组件拆分素材包.zip`，并记录各原件的 SHA-256。复核命令对解包后的组件子包逐件比对。仅从已有 PSD 导出且无拆图原件时，用 `--psd-only` 代替这两个参数。

顶层组名含“背景”“按钮”“图标”“玩法入口”时可自动分类，文字按原生图层类型识别。含多个角色的组以 list 输出的完整 id 作为 categories.json 的键，值为上述四种非文字类别之一。已有明确分类时省略 --categories。示例：
```json
{"2-活动入口/0-签到":"图标","2-活动入口/1-签到铭牌":"按钮"}
```

导出到新目录，生成同名 ZIP；完整交付时，每个可见组件或文字各导出一张最终尺寸 PNG，再读取这些 PNG，按坐标生成独立像素层的 `原尺寸切图复拼.psd`。包内同时保留输入的高清 PSD。仅导出已有 PSD 的模式沿用连续底部背景合并规则。清单每项的 sources 保存 PSD 对应层路径。透明边距使用 PSD 记录的图层边界。输出名字使用层序前缀，两个同名“公告”不会覆盖彼此。

解压成品到新的临时目录，再从包内复核：
```sh
python3 -m zipfile -e deliver-v1.zip unpacked
python3 "$SKILL/scripts/delivery.py" verify unpacked/deliver-v1 independent-check
```

脚本验证逐层像素和清单，输出复拼图、隐藏文字版、12 倍差异图及误差统计。视觉上仍需检查底板残字、透明边缘与原图还原。最后对照原始交付 PSD 的 SHA-256，确认包内没有误放旧版。

以上导出和解包操作均在工作目录进行。脚本中的差异统计使用 PSD 合成预览作为基准。随后按 SKILL.md 步骤 5 分别重开母版和复拼版，与用户提供的原效果图完成显示验收，再将两份 PSD 连同 `高清散图全集/`、`原尺寸散图全集/` 复制到最终交付目录。前者保留原始 PNG 的相对路径和字节内容，后者按切图清单直接参与复拼。

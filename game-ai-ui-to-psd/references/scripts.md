# 原件直缩与验收命令

在 `game-ai-ui-to-psd/` 下执行以下示例，`WORK` 指向本轮工作目录。Python 依赖 Pillow、NumPy、psd-tools 1.27.x。Photoshop 使用 8 位 RGB、sRGB、72 ppi，保存兼容性合成预览。以下 JSX 只在新文档中设置智能对象的显示框和原生排版，不能处理图像像素。执行前告知用户，静默调用编辑器，保留用户已打开的文档。

## 原件留档

单件生成后将原始 PNG 按组件命名。原件、说明、布局、交付包和验收资料分开保存。留档应在任何排版操作之前完成。不要从 PSD、处理后副本或导出物建清单。

```sh
WORK=/path/to/work
python3 scripts/ai_originals.py "$WORK/ai-v1" "$WORK/originals-v1.json"
```

保存打印的清单哈希和每个文件对应的生成记录。交给 Spine 时复用同一个清单文件，两个 Skill 共用留档实现。目录按清单位置解析，移动工作目录时保留相对关系。补件时把合格件原样复制到新目录，新增件直接放入，原路径重出的组件逐一使用 `--regenerated` 声明。

```sh
python3 scripts/ai_originals.py "$WORK/ai-v2" "$WORK/originals-v2.json" \
  --previous "$WORK/originals-v1.json" --regenerated '蓝牌.png'
```

以下示例使用 v1。补件后所有命令和审核资料都应切换到相同的新批次。

## 母版排版

布局 JSON 从后向前列出实例，图层按连续组排列。文件相对布局文件解析。`box` 是画布左上角起算的可见目标框，顺序为 x、y、宽、高。助手只读取原件透明边界来计算等比显示框，既不裁掉透明边距也不保存缩略图。如果框大于可用原图，不放大补足。单独的原生文字保留可编辑性，只在工作区导出文字预览。

```json
{
  "canvas": [1080, 1920],
  "layers": [
    {"group":"背景","name":"乐园夜景","file":"ai-v1/scene.png","box":[0,0,1080,1920]},
    {"group":"按钮","name":"领取底板","file":"ai-v1/button.png","box":[410,950,260,90]},
    {"group":"文字","name":"领取文案","text":"领取","font":"STSongti-SC-Bold","size":32,"color":"FFF3D3","box":[507,974,65,33]}
  ]
}
```

```sh
python3 scripts/assemble.py "$WORK/layout.json" "$WORK/高清智能对象.psd" "$WORK/layout.jsx" \
  --source-lock "$WORK/originals-v1.json"
```

在 Photoshop 静默执行生成的 `layout.jsx`，或按相同要求手工置入原件。校对时只调整位置、等比显示比例、顺序和文案。保留母版版本，核对每个智能对象仍是未经重编码的原始 PNG。脚本没有把文件写进智能对象内部的步骤。不要使用脚本生成图案、描边、字形贴图或修改任何素材的像素。

## 独立直缩核对

母版定稿后，重新从原件制作工作用核对 PSD。输入母版只提供图层顺序、位置、宽高和嵌入来源。助手验证嵌入内容的 SHA-256，检查是否有非等比变换、放大或变形，并生成从原件独立置入的排版指令。整像素显示框只允许同一缩放比例在宽高各自取整时的误差。核对文档没有文字层。

```sh
python3 scripts/proof.py "$WORK/高清智能对象.psd" "$WORK/直缩核对.psd" "$WORK/check.jsx" \
  --source-lock "$WORK/originals-v1.json"
```

在与母版相同的 Photoshop 和色彩设置中静默执行 `check.jsx`，得到 `直缩核对.psd`。检查器拒绝与母版共用智能对象标识的图层，即使改过图层名或另存了文件。不要复制母版、把已导出的 PNG 重新置入或把母版图层栅格化充当独立样本。若两次渲染不一致，检查插值、色彩配置与图层设置，按原件重新排版。不得改图消除误差。没有 Photoshop 时，只有等价编辑器能够独立保存含原件、显示框和单层渲染缓存的两份文档且通过同样核验，才可继续。

## 导出与独立复核

```sh
python3 scripts/delivery.py list "$WORK/高清智能对象.psd"
python3 scripts/delivery.py export "$WORK/高清智能对象.psd" "$WORK/deliver-v1" \
  --source-lock "$WORK/originals-v1.json" --components "$WORK/ai-v1" \
  --notes "$WORK/拆解说明.md" --proof "$WORK/直缩核对.psd"
python3 -m zipfile -e "$WORK/deliver-v1.zip" "$WORK/unpacked-v1"
python3 scripts/delivery.py verify "$WORK/unpacked-v1/deliver-v1" "$WORK/independent-check-v1" \
  --source-lock "$WORK/originals-v1.json"
```

按顶层组名识别背景、按钮、图标、玩法入口、美术字。需要时给 export 传 `--categories categories.json`，用 list 输出的完整图层 id 映射到以上分类。原生文字根据图层类型识别，不能把图像归到原生文字。

```json
{"2-活动入口/0-签到":"图标","2-活动入口/1-签到铭牌":"美术字"}
```

- `--source-lock` 为原件留档文件，`--components` 须为同一个原始目录。没有原件时可使用 list 盘点，不能走无来源的 `--psd-only` 导出。
- 母版智能对象和独立文档须逐实例匹配原件、显示框、图层边界和 RGBA。导出只将母版单层缓存无损封装为 PNG，复拼时逐图放回原坐标。保留背景独立层，不能把多个背景或遮挡物合并后交付。
- `切图坐标.json` 的 `layers[].direct` 记录图像原件路径、哈希、原始尺寸和显示框。每层均有 `sources`、`pngSha256` 和实际边界。原生文字层仅在 `原生文字预览/`，不带 `direct`，不能输出为 Spine 附件。
- 解包后复核清单、两套 PNG、两份成品 PSD、组件子包和独立直缩核对 PSD。验收目录需为新目录或空目录。复拼、隐藏文字和放大差异只用来检查，不得回写到成品。脚本通过后还需执行 SKILL.md 步骤 5 的单件和双 PSD 视觉验收。
- 交付时复制 SKILL.md 步骤 6 的四项成品。核对 PSD 和校验记录留在工作区。旧包缺少直缩证据时，找到原始 AI 输出，从独立核对和重新导出继续。无法追回原件时回到单件生成。

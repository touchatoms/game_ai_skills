# 原件直缩与验收命令

在 `game-ai-ui-to-psd/` 下执行以下示例，`WORK` 指向本轮工作目录。完整流程依赖 Pillow、NumPy、psd-tools 1.27.x。Photoshop 使用 8 位 RGB、sRGB、72 ppi，保存兼容性合成预览。执行前告知用户，静默调用编辑器，保留用户已打开的文档。

## 本机 Photoshop 验证

先确认依赖目录下的 `scripts/photoshop_silent.py`、`scripts/photoshop_worker.py` 和 `scripts/photoshop_worker.js` 已安装。运行 `python3 ../game-ai-ui-component-breakdown/scripts/photoshop_silent.py --check psd` 检查安装版本、实际版本和 JSX 接口。macOS 的检查与正式任务共用同一路由，必要时会启动第二个进程。检查本身不创建或打开文档。首次可能需要授权自动化。

macOS 使用方式

1. 打开一个日常使用的 Photoshop 正式版，保持正常工作。技能通过 Launch Services 请求同一安装路径的新实例且不激活。它记录系统返回的第二个 PID、两个进程的启动时间、路径和版本。记录与互斥锁位于 `~/Library/Application Support/game-ai-ui-to-psd/`，不随项目复制。只准备指令时用 `--generate-only`，不会启动 Photoshop。
2. 各步骤会复用已登记的专用进程，按 PID 定向发送 Apple Event。每次派发前检查进程身份、前台状态和空文档条件。主进程在前台不会阻塞。专用进程在前台时切回主进程或 Codex，有文件时由用户保存并关闭专用窗口中的文件，之后回复「继续」。不要在排版过程中切入专用窗口。并发任务被拒绝时等待当前任务结束。
3. 任务结束后保留专用进程，便于下次复用。若专用进程已退出而主进程仍在，下次调用会新建专用进程。若主进程退出、存在未登记的多实例或身份变化，暂停并核实。请用户先保存工作并自行整理到仅有一个日常实例，再重试。不得自动关闭其他进程、按应用名重试或将任意已有实例设为专用。超时后先检查输出和弹窗，确认执行结束再使用新路径。两个进程共享内存、暂存盘和用户环境，避免同时修改全局首选项。
## Windows 单实例自动等待

Windows 在每次发送 JSX 前检查唯一存活的 Photoshop。前台占用或焦点暂不可用时，保持任务运行并自动等待。切到其他软件稳定约 1 秒后自动恢复，发送前再次检查。每次进入等待和恢复时都要立即在对话中分别提示用户，等待期间不重复提醒，无需用户回复。执行时持续读取脚本的标准错误输出，使用可轮询的命令会话，收到「已暂停」或「正在恢复执行」时，在对话中立即用独立一行加粗高亮对应状态，分别使用「🟡 **PS 任务已暂停**」和「🟢 **PS 任务已恢复，正在继续执行**」。不得手动切窗、模拟输入、重复提交任务或中断已发出的 JSX。

等待时间不计入单次脚本执行超时。等待期间进程重启、出现多实例或接口异常时停止并报告。

单独检查已有 PSD 只需 Python、Pillow 和本机 Photoshop。第二个参数必须是新目录。

```sh
WORK=/path/to/work
python3 scripts/photoshop_verify.py "$WORK/母版.psd" "$WORK/打开检查"
```

[验证器](../scripts/photoshop_verify.py)将 PSD 原样复制到唯一临时路径，调用[随附 JSX](../scripts/photoshop_verify.jsx)重开，读取画布与图层，并由 Photoshop 直接另存整屏 PNG。关闭副本时不保存 PSD，恢复原活动文档和对话框设置。成功后查看 `验证.json` 和 `document.png`。失败时退出码非零，报告写入错误原因。只查打开和预览能力时无需准备原件清单。

完整导出由 `delivery.py export` 自动检查三份 PSD，并比对 8 位 RGB、画布及从下到上的图层结构。报告中 `layers` 每行依次记录层级深度、类型、可见性和名称。检查失败时不生成交付目录或 ZIP，按命令输出定位问题。不要通过拼合图层、丢弃智能对象或栅格化文字来绕过验证。

校验包内的 `Photoshop验收/` 保存 `验证.json` 和 `master.png`、`proof.png`、`sprite.png`，分别对应高清母版、直缩核对稿和复拼版。`切图坐标.json` 的 `photoshopSha256` 绑定报告。解包后的 `delivery.py verify` 复核报告、PSD、图层和预览，复用本次验证，无需再次启动 Photoshop。旧包缺少记录时，从留档原件、母版和核对稿重新导出。

维护脚本时运行 `python3 -m unittest discover -s tests`。默认模拟自动化接口。设置环境变量 `RUN_PHOTOSHOP_TESTS=1` 可额外调用本机 Photoshop，确认正常 PSD 能打开、截断文件会被拒绝。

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

命令默认生成并静默执行排版指令，无需再次运行 JSX。仅准备指令时加 `--generate-only`，不会调用 Photoshop 或产出 PSD。校对时只调整位置、等比显示比例、顺序和文案。保留母版版本，核对每个智能对象仍是未经重编码的原始 PNG。脚本没有把文件写进智能对象内部的步骤。不要使用脚本生成图案、描边、字形贴图或修改任何素材的像素。

## 独立直缩核对

母版定稿后，重新从原件制作工作用核对 PSD。输入母版只提供图层顺序、位置、宽高和嵌入来源。助手验证嵌入内容的 SHA-256，检查是否有非等比变换、放大或变形，并生成从原件独立置入的排版指令。整像素显示框只允许同一缩放比例在宽高各自取整时的误差。核对文档没有文字层。

```sh
python3 scripts/proof.py "$WORK/高清智能对象.psd" "$WORK/直缩核对.psd" "$WORK/check.jsx" \
  --source-lock "$WORK/originals-v1.json"
```

命令默认在后台执行核对指令，沿用母版的 Photoshop 和色彩设置。可用 `--generate-only` 仅生成 JSX。默认输出为 `直缩核对.psd`。检查器拒绝与母版共用智能对象标识的图层，即使改过图层名或另存了文件。不要复制母版、把已导出的 PNG 重新置入或把母版图层栅格化充当独立样本。若两次渲染不一致，检查插值、色彩配置与图层设置，按原件重新排版。不得改图消除误差。缺少本机 Photoshop 时可盘点文件，保留待验状态。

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

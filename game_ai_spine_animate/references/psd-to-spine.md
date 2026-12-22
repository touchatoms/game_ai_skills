# 双 PSD 交接与 Spine 生成

在本 Skill 目录运行命令，沿用[上游导出环境](../../game-ai-ui-to-psd/references/scripts.md)。以下路径均为示例。`WORK` 指向本轮工作目录，`unpacked/deliver-v1/` 是从上游校验 ZIP 新解出的目录，内有 `切图坐标.json`。`交付/` 是上游步骤 6 的四项成品目录。Spine 输出使用两者之外的新路径。

## 原件留档

在本 Skill 目录执行。每批把 AI 直接生成的高清 PNG 原样保存在独立目录，提示词和生成记录另存。置入 PSD 之前运行以下命令。验收时保留原目录以便复算，不能把导出的高清目录或经过校准的副本当原件。明确接续且保留了可追溯的首次生成文件时，可据实补录并说明留档时间。

```sh
WORK=/path/to/work
python3 scripts/lock_sources.py "$WORK/ai-v1" "$WORK/originals-v1.json"
```

按[上游命令](../../game-ai-ui-to-psd/references/scripts.md)使用同一份原件清单，先独立直缩核对，再传入 `--source-lock`、`--components`、`--proof` 和拆解说明。核验也要传同一个 `--source-lock`。原生文字预览不能选为贴图，只有含 `direct` 记录的图像才可参与绑定。保留脚本打印的 `sourceLockSha256`。该记录能发现留档之后的改动，无法判定留档之前的文件是否确由 AI 生成，需另核对生成记录。

## 步骤 5 和 6 的验收记录

由执行 Skill 的助手在工作目录写 `review.json`。路径相对该 JSON 解析。引用[本机 Photoshop 验证](../../game-ai-ui-to-psd/references/scripts.md#本机-photoshop-验证)生成的同批预览或其逐字节副本，对照原图后记录各自看到的结果。下方为待验模板，替换路径、哈希、观察和结论。每份确认通过后才将对应的 `passed` 改为 `true`。不要复制原图充当预览，不能根据脚本返回值填写视觉结论。

```json
{
  "reference": "原效果图.png",
  "delivery": "交付",
  "sourceLock": "originals-v1.json",
  "sourceLockSha256": "",
  "manifestSha256": "",
  "isolatedNote": "",
  "master": {
    "preview": "unpacked/deliver-v1/Photoshop验收/master.png",
    "sha256": "",
    "note": "",
    "passed": false
  },
  "sprite": {
    "preview": "unpacked/deliver-v1/Photoshop验收/sprite.png",
    "sha256": "",
    "note": "",
    "passed": false
  }
}
```

`manifestSha256` 是本次解包得到的 `切图坐标.json` 的 SHA-256。`isolatedNote` 记录隐藏其他层后各独立组件与高清原件对照的实际观察，涉及修复时写明旧问题部位。脚本还会复核原件目录、嵌入内容、交付两套散图及复拼像素。

`master` 对应高清智能对象版，`sprite` 对应原尺寸复拼版。用实际重开的两份 PSD 分别计算 SHA-256，填入 64 位小写十六进制摘要。可用以下命令核对交付副本。

```sh
WORK=/path/to/work
shasum -a 256 "$WORK/originals-v1.json" "$WORK/unpacked/deliver-v1/切图坐标.json"
shasum -a 256 "$WORK/交付/高清智能对象.psd" "$WORK/交付/原尺寸切图复拼.psd"
```

脚本检查两份记录、三张图的画布、两份 PSD 的哈希、两个散图目录的相对路径与内容，并调用上游逐层复核。保留记录与预览，版本变更后重新对照。脚本无法代替视觉判断。

## 由刚性部件直接生成 JSON

先看 `切图坐标.json` 中每个目标部件的 `sources`、`file`、`z` 和实际像素。按项目的[版本要求](https://esotericsoftware.com/spine-versioning)和动作设计编写 `rig.json`。示例用手带动挂件，假设手的层序为 2、挂件为 1，背景 0 留在 PSD。支点、层号、帧率、版本和关键帧都要按实际素材调整。

```json
{
  "spine": "4.2.43",
  "fps": 30,
  "bones": [
    {"name": "hand", "pivot": [20, 18], "layers": [2]},
    {"name": "charm", "parent": "hand", "pivot": [16, 21], "layers": [1]}
  ],
  "animations": {
    "idle": {
      "bones": {
        "hand": {
          "translate": [{"time": 0, "y": 0}, {"time": 0.5, "y": 5}, {"time": 1, "y": 0}]
        },
        "charm": {
          "rotate": [{"time": 0, "value": 0}, {"time": 0.7, "value": 12}, {"time": 1, "value": 0}]
        }
      }
    }
  }
}
```

- `root` 位于画布中心，由工具创建。先列父骨骼，再列子骨骼。`pivot` 始终相对原画布左上角，向右、向下为正。设置姿势的各骨骼无旋转、缩放为 1。
- `layers` 填归属该骨骼的 z 值，可多个。控制骨骼可用空数组。每层只能绑定一次，插槽按 z 升序排列，同名实例分开保存。
- `animations` 沿用 [Spine JSON](https://esotericsoftware.com/spine-json-format) 的骨骼时间轴，时间单位为秒。平移用相对设置姿势的 `x`、`y`，向上为正。旋转用 `value`，单位为度。可按目标导出样例填写 `curve`。示例只演示数据结构，实际动作要调节缓动、惯性和循环衔接。

```sh
python3 scripts/prepare_parts.py "$WORK/unpacked/deliver-v1" "$WORK/spine-v1" \
  --review "$WORK/review.json" --rig "$WORK/rig.json"
```

输出 `character.json`、`images/part_NNN.png` 和 `parts.json`。PNG 逐字节复制，定位表记录原文件、PSD 层路径、世界坐标和验收记录摘要。导入时以 `character.json` 所在目录为基准解析 `./images/`。回到主流程检查静态复原、极限姿势和连续播放。

## 需要自定义绑定时

涉及网格、替换附件、其他 Spine 版本或自定义骨架时，从同一验收入口仅准备目标图层。替换姿势使用各自验收包与新输出目录，合并时按部件和姿势命名，避免同 z 文件相互覆盖。

```sh
python3 scripts/prepare_parts.py "$WORK/unpacked/deliver-v1" "$WORK/spine-custom" \
  --review "$WORK/review.json" --z 1 2
```

此命令只生成 `parts.json` 和 `images/`。继续按项目导出样例制作骨架、皮肤、附件和关键帧，再执行主流程的三项验收。


## 补件与替换姿势

假设动作露出了原本没有的提环，还需要 AI 重出有裂纹的灯身。先按主流程用 AI 生成这两张独立原件。新目录 `ai-v2` 包含原样复制的未改件、新增的提环及替换的灯身。不要覆盖 v1。只有同路径换图才写 `--regenerated`，可多次指定。脚本比对两次原件，禁止静默改动其余文件。

```sh
python3 scripts/lock_sources.py "$WORK/ai-v2" "$WORK/originals-v2.json" \
  --previous "$WORK/originals-v1.json" --regenerated "灯身.png"
```

将本批完整原件置入新版 PSD，按上游步骤 2 至 6 完成复验和交付。更新 `review-v2.json` 和 `rig-v2.json`，再用 v2 解包目录执行 `prepare_parts.py`。新增件不一定在最上层，须重新核对原图层实例与 z。常规修订只用最新整批。

互斥姿势如闭眼可另交付独立双 PSD 包，按同一流程验证。用 `--prefix closed_` 让补充包中的 `part_002` 变为 `closed_part_002`，避免与默认姿势重名。将各包脚本产出的文件按原名逐字节复制到全新的 `images/`，在同一插槽配置替换附件。只选择最终实际引用的图层，保留各自的 `parts.json`、审核和来源清单。

```sh
python3 scripts/prepare_parts.py "$WORK/unpacked/closed" "$WORK/closed" \
  --review "$WORK/review-closed.json" --z 2 --prefix closed_
```

## 成品复核

对交付 JSON 同级的 `images/` 和自动发现的 `.atlas`、`.atlas.txt` 做复核。以下例子为单包。若有经过独立验收的补充姿势，在同一条命令中追加 `--source "$WORK/unpacked/closed" "$WORK/review-closed.json" "$WORK/closed/parts.json"`。图集在其他位置时显式传入 `--atlas`。

```sh
python3 scripts/verify_spine.py "$WORK/spine-v1/character.json" \
  --source "$WORK/unpacked/deliver-v1" "$WORK/review.json" "$WORK/spine-v1/parts.json"
```

校验器重跑上游核验并重建映射。要求附件路径、定位表和最终散图集合相同，PNG 字节与 PSD 导出完全一致。图集用独立区域名、原尺寸、直通 Alpha 的 PNG 页，关闭裁边、旋转、索引合并及区域内颜色处理。间距可设在区域外。支持 `bounds` 和 `xy/size` 两种格式，逐区核对全部 RGBA。没有图集时只验证散图和 JSON。目标引擎若另需特殊打包，保留已验证的无损版，另按目标格式验证，不把未验证的发布包标为通过。

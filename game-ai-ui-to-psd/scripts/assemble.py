"""生成 Photoshop 排版指令。仅置入原始智能对象、设置显示框并排版原生文字。"""

import argparse
import json
import math
from pathlib import Path

from direct_scale import source_set
from PIL import Image


def layout(config, base, folder, hashes):
    canvas = config["canvas"]
    if len(canvas) != 2 or not all(type(v) is int and v > 0 for v in canvas):
        raise ValueError("画布尺寸无效")
    placed = set()
    for row in config["layers"]:
        box = row["box"]
        if not (
            len(box) == 4
            and all(map(math.isfinite, box))
            and min(box[2:]) > 0
            and row["group"]
            and row["name"]
            and ("file" in row) != ("text" in row)
        ):
            raise ValueError(f"布局字段有误 {row}")
        if "file" not in row:
            if not (row.get("font") and row.get("size", 0) > 0 and row.get("color")):
                raise ValueError("文字需指定字体、字号和颜色")
            continue
        if row.get("fit", "contain") != "contain" or set(row) - {"name", "file", "group", "box", "fit"}:
            raise ValueError("图像仅支持原件等比缩小和定位，禁止拉伸、旋转或脚本改图")
        src = (base / row["file"]).resolve()
        if not src.is_relative_to(folder) or src.relative_to(folder).as_posix() not in hashes:
            raise ValueError(f"只能置入留档目录内的原件 {src}")
        placed.add(src.relative_to(folder).as_posix())
        with Image.open(src) as image:
            w, h = image.size
            bounds = image.convert("RGBA").getchannel("A").getbbox()
        if not bounds:
            raise ValueError(f"全透明原件 {src}")
        l, t, r, b = bounds
        x, y, bw, bh = box
        scale = min(bw / (r - l), bh / (b - t))
        if scale > 1:
            raise ValueError(f"禁止放大，请用 AI 重出足够大的原件 {src}")
        row["file"] = str(src)
        row["full"] = [
            x + (bw - (r + l) * scale) / 2,
            y + (bh - (b + t) * scale) / 2,
            w * scale,
            h * scale,
        ]
    if placed != set(hashes):
        raise ValueError(f"布局未使用全部 AI 原件 {sorted(set(hashes) - placed)}")
    return config


def write_jsx(config, output, jsx):
    if output.exists() or jsx.exists() or output.resolve() == jsx.resolve():
        raise FileExistsError("请选择新的 PSD 和 JSX 路径")
    if output.suffix.lower() != ".psd" or jsx.suffix.lower() != ".jsx":
        raise ValueError("输出文件扩展名应为 .psd 和 .jsx")
    template = Path(__file__).with_name("place.jsx").read_text(encoding="utf-8")
    args = json.dumps([config, str(output.resolve())], ensure_ascii=True)
    source = template.rstrip() + ".apply(null," + args + ");\n"
    with jsx.open("x", encoding="utf-8") as f:
        f.write(source)
    return source


def render(source, output):
    from photoshop_verify import run_jsx
    if run_jsx(source) != "SAVED" or not output.is_file() or not output.stat().st_size:
        raise ValueError("Photoshop 没有确认保存 PSD")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("layout", type=Path)
    ap.add_argument("output_psd", type=Path)
    ap.add_argument("jsx", type=Path)
    ap.add_argument("--source-lock", type=Path, required=True)
    ap.add_argument("--generate-only", action="store_true", help="仅生成 JSX，不调用 Photoshop")
    args = ap.parse_args()
    try:
        folder, hashes, _ = source_set(args.source_lock)
        config = json.loads(args.layout.read_text(encoding="utf-8"))
        source = write_jsx(
            layout(config, args.layout.resolve().parent, folder, hashes), args.output_psd, args.jsx
        )
        if not args.generate_only:
            render(source, args.output_psd)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        ap.error(str(exc))

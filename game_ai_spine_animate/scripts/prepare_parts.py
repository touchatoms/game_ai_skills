"""复核双 PSD 交付与显示验收记录，再按指定图层准备贴图或生成 Spine JSON。"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from lock_sources import digest, verify_sources
from spine_json import build_spine

DELIVERY = Path(__file__).resolve().parents[2] / "game-ai-ui-to-psd" / "scripts" / "delivery.py"


def png_files(folder):
    return {p.relative_to(folder): p for p in folder.rglob("*")
            if p.is_file() and p.suffix.lower() == ".png"}


def check_review(root, manifest, review_path):
    """只检查证据是否齐全、是否同批。原图显示一致性由执行者逐份判断。"""
    review = json.loads(review_path.read_text(encoding="utf-8"))
    base = review_path.parent
    final = (base / review["delivery"]).resolve()
    if final == root:
        raise ValueError("请先完成步骤 6，分别保留解包目录和最终交付目录")
    images = [(base / review["reference"]).resolve()]
    for key, source, name in (("master", manifest["psd"], "高清智能对象.psd"),
                              ("sprite", manifest["spritePSD"], "原尺寸切图复拼.psd")):
        record = review[key]
        if record.get("passed") is not True or not record.get("note", "").strip():
            raise ValueError(f"{name} 缺少对照原图的通过记录或实际观察")
        if record["sha256"] != digest(root / source) or record["sha256"] != digest(final / name):
            raise ValueError(f"{name} 与验收记录或解包文件不一致，请重新核实版本")
        images.append((base / record["preview"]).resolve())
    if len(set(images)) != 3:
        raise ValueError("需分别保留原效果图和两份 PSD 重开后的独立预览")
    for key, preview in zip(("master", "sprite"), images[1:]):
        rendered = root / "Photoshop验收" / (key + ".png")
        if not rendered.is_file() or digest(preview) != digest(rendered):
            raise ValueError(f"{key} 缺少本批 Photoshop 重开预览或验收用图已变化")
    for path in images:
        with Image.open(path) as image:
            if list(image.size) != manifest["canvas"]:
                raise ValueError(f"原图或预览画布不符：{path}")
            image.verify()
    for folder in (manifest["originalsDir"], manifest["spritesDir"]):
        expected, actual = png_files(root / folder), png_files(final / folder)
        if not expected or expected.keys() != actual.keys():
            raise ValueError(f"交付目录 {folder} 与解包文件清单不符")
        for rel, path in expected.items():
            if digest(path) != digest(actual[rel]):
                raise ValueError(f"交付散图与解包内容不一致：{folder}/{rel}")
    lock_hash = verify_sources(review_path, review, root, final, manifest)
    return final, lock_hash, (base / review["sourceLock"]).resolve()


def checked_parts(root, review, selection, prefix=""):
    if not re.fullmatch(r"[A-Za-z0-9_-]*", prefix):
        raise ValueError("贴图前缀只允许字母、数字、下划线和短横线")
    root = root.resolve()
    manifest = json.loads((root / "切图坐标.json").read_text(encoding="utf-8"))
    if (manifest.get("spritesDir") != "原尺寸散图全集"
            or manifest.get("originalsDir") != "高清散图全集"
            or manifest.get("spritePSD") != "原尺寸切图复拼.psd"
            or "拆解说明.md" not in manifest.get("componentHashes", {})
            or not any(k.startswith("素材/") for k in manifest["componentHashes"])):
        raise ValueError("需要 game-ai-ui-to-psd 完整导出包，不能使用单 PSD 导出")
    master = (root / manifest["psd"]).resolve()
    if master.parent != root or master.suffix.lower() != ".psd" or master == root / manifest["spritePSD"]:
        raise ValueError("清单缺少独立的高清智能对象 PSD")
    sprites = root / manifest["spritesDir"]

    width, height = manifest["canvas"]
    layers = manifest["layers"]
    if (manifest["origin"] != "左上" or not layers
            or any(type(n) is not int or n <= 0 for n in (width, height))):
        raise ValueError("画布、坐标原点或图层清单无效")
    final, lock_hash, source_lock = check_review(root, manifest, review)
    # 沿用上游的逐层像素检查，保留原验收记录。通过后才计算附件坐标。
    with TemporaryDirectory() as report:
        subprocess.run([sys.executable, DELIVERY, "verify", root, report,
                        "--source-lock", source_lock], check=True)

    if not selection or any(type(z) is not int or not 0 <= z < len(layers) for z in selection):
        raise ValueError("请按切图坐标.json 中的 z 明确选择目标图层")
    selected = set(selection)
    if len(selected) != len(selection):
        raise ValueError("同一图层不能重复绑定")

    parts = []
    for z, layer in enumerate(layers):
        if layer["z"] != z:
            raise ValueError("图层必须按 z 从 0 连续递增")
        if z not in selected:
            continue
        if not layer.get("direct"):
            raise ValueError("原生文字预览不能进入 Spine，请先用 AI 生成独立美术字并重新走 PSD 验收")
        path = (root / layer["file"]).resolve()
        if (not path.is_relative_to(sprites) or path.suffix.lower() != ".png"
                or path.relative_to(root).as_posix() != layer["file"]):
            raise ValueError(f"原尺寸散图路径错误：{path}")
        x, y, w, h = (layer[k] for k in ("x", "y", "w", "h"))
        parts.append({
            "name": f"{prefix}part_{z:03d}", "z": z, "sha256": digest(path),
            "sourceFile": layer["file"], "sources": layer["sources"],
            "width": w, "height": h,
            "worldX": x + w / 2 - width / 2,
            "worldY": height / 2 - y - h / 2,
        })

    data = {"prefix": prefix, "sourceLockSha256": lock_hash,
            "canvas": [width, height], "parts": parts, "reviewSha256": digest(review),
            "manifestSha256": digest(root / "切图坐标.json")}
    return data, final


def prepare(root, output, review, selection=None, rig=None, prefix=""):
    if output.exists():
        raise FileExistsError(f"输出目录已存在：{output}")
    if rig is not None:
        selection = [z for bone in rig["bones"] for z in bone["layers"]]
    data, final = checked_parts(root, review, selection, prefix)
    if any(output.resolve().is_relative_to(d) for d in (root.resolve(), final)):
        raise ValueError("请在验收包和 PSD 交付目录外指定新的 Spine 工作目录")
    parts = data["parts"]
    files = {"parts.json": data}
    if rig is not None:
        files["character.json"] = build_spine(data, rig)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as work:
        stage = Path(work) / "project"
        images = stage / "images"
        images.mkdir(parents=True)
        for part in parts:
            target = images / (part["name"] + ".png")
            shutil.copyfile(root / part["sourceFile"], target)
            if digest(target) != part["sha256"]:
                raise ValueError(f"复制贴图时文件发生变化：{target.name}")
        for filename, obj in files.items():
            (stage / filename).write_text(json.dumps(obj, ensure_ascii=False, indent=2,
                                                     allow_nan=False) + "\n", encoding="utf-8")
        stage.rename(output)
    return len(parts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="含切图坐标.json 的解包目录")
    parser.add_argument("output", type=Path, help="新建的 Spine 工作目录")
    parser.add_argument("--review", type=Path, required=True, help="两份 PSD 的原图显示验收记录 JSON")
    parser.add_argument("--prefix", default="", help="多姿势分包时使用独立贴图前缀")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--rig", type=Path, help="绑定和关键帧配置，生成 character.json")
    mode.add_argument("--z", type=int, nargs="+", help="只准备指定图层，供自定义绑定使用")
    args = parser.parse_args()
    try:
        config = json.loads(args.rig.read_text(encoding="utf-8")) if args.rig else None
        count = prepare(args.package, args.output, args.review, args.z, config, args.prefix)
    except subprocess.CalledProcessError:
        parser.error("双 PSD 导出包复核失败，请按上方提示检查上游依赖和素材")
    except KeyError as exc:
        parser.error(f"清单、验收记录或绑定配置缺少字段 {exc}")
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
    status = "已生成 character.json，请导入并检查动作" if args.rig else "尚需制作骨骼与动画"
    print(f"已准备 {count} 张贴图和定位清单。{status}。")

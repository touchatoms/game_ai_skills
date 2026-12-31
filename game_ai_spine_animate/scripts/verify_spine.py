"""交付前从上游解包目录复核最终的 Spine JSON、散图和可选无损图集。"""

import argparse
import json
import subprocess
from pathlib import Path

from PIL import Image

from prepare_parts import checked_parts, digest


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def verified_images(sources):
    result = {}
    batches = set()
    for package, review, tracking in sources:
        data = read(tracking)
        selected = [p["z"] for p in data["parts"]]
        expected, _ = checked_parts(package, review, selected, data["prefix"])
        if data != expected:
            raise ValueError(f"贴图记录与 PSD 导出不一致，请重新生成 {tracking}")
        if batches and not data["prefix"]:
            raise ValueError("补充姿势包需指定独立 --prefix，禁止混入普通旧批次")
        if data["manifestSha256"] in batches:
            raise ValueError("同一批次请一次选齐需要的图层")
        batches.add(data["manifestSha256"])
        for p in expected["parts"]:
            name = p["name"]
            if name in result:
                raise ValueError(f"跨包贴图重名 {name}，请使用 --prefix 区分姿势")
            result[name] = package / p["sourceFile"]
    return result


def attachment_paths(skeleton, expected):
    names = set()
    skins = skeleton["skins"]
    groups = skins.values() if isinstance(skins, dict) else (skin["attachments"] for skin in skins)
    for slots in groups:
        for attachments in slots.values():
            for key, spec in attachments.items():
                kind = spec.get("type", "region")
                if kind in ("point", "boundingbox", "clipping", "path"):
                    continue
                if kind not in ("region", "mesh", "linkedmesh", "weightedmesh", "skinnedmesh"):
                    raise ValueError(f"无法识别附件类型 {kind}，请补充来源核对")
                path = spec.get("path", spec.get("name", key))
                seq = spec.get("sequence")
                if seq is None:
                    if key in expected and key != path:
                        raise ValueError(f"骨架附件编号与贴图路径不一致 {key} → {path}")
                    names.add(path)
                else:
                    start, count = seq.get("start", 1), seq["count"]
                    if count < 1:
                        raise ValueError("序列附件缺少帧")
                    names.update(path + str(i).zfill(seq.get("digits", 0))
                                 for i in range(start, start + count))
    return names


def same_names(label, expected, found):
    if set(expected) != set(found):
        raise ValueError(f"{label}与 PSD 清单不一致。缺少 {sorted(set(expected)-set(found))}，"
                         f"未登记 {sorted(set(found)-set(expected))}。缺件须先回到上游生成、导出并复验")


def atlas_blocks(path):
    # Atlas 约定空行分隔页，页名和区域名独占一行。
    pages, page = [], None
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line:
            page = fields = None
        elif page is None:
            page, fields, regions = line, {}, {}
            pages.append((page, fields, regions))
        elif ":" not in line:
            if line in regions:
                raise ValueError(f"图集区域重复 {line}")
            fields = regions[line] = {}
        else:
            key, value = line.split(":", 1)
            key = key.strip()
            if key in fields:
                raise ValueError(f"图集字段重复 {key}")
            fields[key] = value.strip()
    return pages


def numbers(value):
    return tuple(int(token.strip()) for token in value.split(","))


def verify_atlas(path, sources):
    seen, pages = set(), set()
    for page, header, regions in atlas_blocks(path):
        image = (path.parent / page).resolve()
        if (not image.is_relative_to(path.parent.resolve()) or image in pages
                or header.get("pma", "false") != "false" or not regions):
            raise ValueError(f"请使用可逐区比对的独立直通 Alpha PNG 图集页 {page}")
        pages.add(image)
        with Image.open(image) as atlas:
            if atlas.format != "PNG" or ("size" in header and numbers(header["size"]) != atlas.size):
                raise ValueError(f"图集页格式或尺寸不符 {page}")
            pixels = atlas.convert("RGBA")
        for name, meta in regions.items():
            if name not in sources or name in seen or meta.get("index", "-1") != "-1":
                raise ValueError(f"图集区域未登记、重名或带索引 {name}")
            seen.add(name)
            if (("bounds" in meta and ("xy" in meta or "size" in meta))
                    or ("offsets" in meta and ("offset" in meta or "orig" in meta))):
                raise ValueError(f"图集区域坐标冲突 {name}")
            if "bounds" in meta:
                x, y, w, h = numbers(meta["bounds"])
            else:
                x, y = numbers(meta["xy"])
                w, h = numbers(meta["size"])
            if (meta.get("rotate", "false") not in ("0", "false")
                    or numbers(meta.get("offset", "0,0")) != (0, 0)
                    or numbers(meta.get("orig", f"{w},{h}")) != (w, h)
                    or numbers(meta.get("offsets", f"0,0,{w},{h}")) != (0, 0, w, h)
                    or x < 0 or y < 0 or w < 1 or h < 1 or x+w > pixels.width or y+h > pixels.height):
                raise ValueError(f"图集区域须关闭裁边、旋转并位于页内 {name}")
            with Image.open(sources[name]) as source:
                if (source.size != (w, h) or source.convert("RGBA").tobytes()
                        != pixels.crop((x, y, x+w, y+h)).tobytes()):
                    raise ValueError(f"图集区域与 PSD 原尺寸散图像素不符 {name}")
    same_names("图集区域", sources, seen)
    return len(pages)


def verify(project, sources, atlas=None):
    expected = verified_images(sources)
    skeleton = read(project)
    root = project.resolve().parent
    folder = root / "images"
    if (root / skeleton["skeleton"].get("images", "./images/")).resolve() != folder:
        raise ValueError("骨架必须从同级 images 解析散图")
    same_names("骨架附件", expected, attachment_paths(skeleton, expected))
    same_names("散图目录", {name + ".png" for name in expected},
               {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()
                and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".avif", ".tga")})
    for name, source in expected.items():
        target = folder / (name + ".png")
        if target.resolve() != target or digest(source) != digest(target):
            raise ValueError(f"最终散图与 PSD 导出字节不符 {name}，禁止直接修改或替换 images")
    atlases = set(root.glob("*.atlas")) | set(root.glob("*.atlas.txt"))
    if atlas:
        atlases.add(atlas.resolve())
    pages = sum(verify_atlas(p, expected) for p in atlases)
    return len(expected), pages


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="实际交付的 Spine JSON")
    parser.add_argument("--source", type=Path, nargs=3, action="append", required=True,
                        metavar=("PACKAGE", "REVIEW", "PARTS"), help="解包目录、验收记录、定位清单，可按姿势重复")
    parser.add_argument("--atlas", type=Path, help="额外图集文件，默认检查 JSON 同级的所有 .atlas 和 .atlas.txt")
    args = parser.parse_args()
    try:
        count, pages = verify(args.project, args.source, args.atlas)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.CalledProcessError) as exc:
        parser.error(f"Spine 贴图验收失败：{exc}")
    print(f"已核对全部 {count} 张 PSD 来源散图、骨架附件和 {pages} 页图集。")

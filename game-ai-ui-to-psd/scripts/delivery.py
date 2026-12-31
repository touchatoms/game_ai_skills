"""原样导出 Photoshop 原生直缩结果，并核对 AI 原件、独立直缩样本和两份 PSD。"""

import argparse
import hashlib
import json
import re
import shutil
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import photoshop_verify
from ai_originals import compare, digest
from direct_scale import compare_proof, describe, source_set
from PIL import Image
from psd_tools import PSDImage
from psd_tools.api.layers import PixelLayer
from psd_tools.constants import BlendMode, ColorMode

CATS = ["背景", "按钮", "图标", "玩法入口", "美术字", "文字"]


def check(ok, why):
    if not ok:
        raise ValueError(why)


def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def dump(p, x):
    p.write_text(json.dumps(x, ensure_ascii=False, indent=2), encoding="utf-8")


def walk(group, base=()):
    for i, l in enumerate(group):
        if not l.visible:
            continue
        path = (*base, f"{i}-{l.name}")
        check(
            l.opacity == 255
            and l.blend_mode
            in ([BlendMode.NORMAL, BlendMode.PASS_THROUGH] if l.is_group() else [BlendMode.NORMAL])
            and not (l.has_mask() or l.has_vector_mask() or l.has_effects() or l.clipping)
            and getattr(l, "fill_opacity", 255) == 255,
            "禁止蒙版、合成特效、透明度调整和剪贴图层 " + l.name,
        )
        if l.is_group():
            yield from walk(l, path)
        else:
            check(l.kind in ("pixel", "type", "smartobject"), "需要 Photoshop 渲染 " + l.name)
            yield "/".join(path), l


def load(p):
    d = PSDImage.open(p)
    check(d.color_mode == ColorMode.RGB and d.depth == 8, "脚本仅处理 8 位 RGB")
    return d, dict(walk(d))


def raster(l):
    im = l.topil()
    check(im is not None, "缺少预渲染像素 " + l.name)
    return im.convert("RGBA")


def classify(k, l, over):
    if l.kind == "type":
        return "文字"
    if k in over:
        return over[k]
    name = k.split("/")[0].split("-", 1)[1]
    return next((c for c in CATS[:-1] if c in name), None)


def checkdir(root, rel):
    p = (root / rel).resolve()
    check(p.is_relative_to(root.resolve()), "文件越界")
    return p


COMPONENT_ZIP = "组件拆分素材包.zip"
ORIGINALS_DIR = "高清散图全集"
SPRITES_DIR = "原尺寸散图全集"
TEXT_DIR = "原生文字预览"
SPRITE_PSD = "原尺寸切图复拼.psd"
PROOF_PSD = "原件直缩核对.psd"
PHOTOSHOP_DIR = "Photoshop验收"


def component_sources(folder, notes):
    check(folder.is_dir() and notes.is_file(), "缺少组件原件目录或拆解说明")
    files = {
        f"素材/{f.relative_to(folder).as_posix()}": f
        for f in sorted(folder.rglob("*"))
        if f.is_file() and f.suffix.lower() == ".png"
    }
    check(files, "组件目录没有 PNG")
    files["拆解说明.md"] = notes
    return files


def check_components(z, hashes):
    check(sorted(z.namelist()) == sorted(hashes), "组件包文件缺失、重复或多余")
    for k, h in hashes.items():
        check(hashlib.sha256(z.read(k)).hexdigest() == h, "组件内容不符 " + k)


def build_sprite_psd(root, manifest):
    doc = PSDImage.new("RGBA", tuple(manifest["canvas"]), color=(0, 0, 0, 0))
    for entry in manifest["layers"]:
        path = checkdir(root, entry["file"])
        with Image.open(path) as image:
            layer = PixelLayer.frompil(image.convert("RGBA"), doc, top=entry["y"], left=entry["x"])
            layer.name = path.stem
    doc.save(root / manifest["spritePSD"])


def layer_tree(group, level=0):
    for layer in group:
        yield [level, layer.kind, layer.visible, layer.name]
        if layer.is_group():
            yield from layer_tree(layer, level + 1)


def verify_sprite_psd(root, manifest):
    doc = PSDImage.open(checkdir(root, manifest["spritePSD"]))
    entries = manifest["layers"]
    check(list(doc.size) == manifest["canvas"] and len(doc) == len(entries), "复拼版画布或层数不符")
    for layer, entry in zip(doc, entries):
        path = checkdir(root, entry["file"])
        check(
            layer.kind == "pixel" and layer.visible and layer.name == path.stem,
            "复拼图层不符 " + path.name,
        )
        check((layer.left, layer.top) == (entry["x"], entry["y"]), "复拼图层位置不符 " + path.name)
        with Image.open(path) as image:
            pixels = raster(layer)
            check(
                pixels.size == image.size and pixels.tobytes() == image.convert("RGBA").tobytes(),
                "复拼图层像素不符 " + path.name,
            )
    return list(layer_tree(doc))


def verify_photoshop(root, manifest, expected):
    folder = checkdir(root, PHOTOSHOP_DIR)
    report = checkdir(folder, photoshop_verify.REPORT)
    check(
        report.is_file() and digest(report) == manifest.get("photoshopSha256"),
        "缺少本批 Photoshop 重开记录或报告已变化，请用本地 Photoshop 重新导出",
    )
    data = read(report)
    check(data.get("passed") is True and set(data["files"]) == set(expected), "Photoshop 验证未通过")
    for key, (path, layers) in expected.items():
        row = data["files"][key]
        check(
            row["version"] and row["file"] == path.name and row["sha256"] == digest(path),
            f"{path.name} 与 Photoshop 重开记录不符",
        )
        check(
            row["canvas"] == manifest["canvas"] and row["mode"] == "DocumentMode.RGB"
            and row["depth"] == "BitsPerChannelType.EIGHT",
            f"Photoshop 重开后画布或颜色模式不符 {path.name}",
        )
        actual = row["layers"]
        check(len(actual) == len(layers),
              f"Photoshop 重开后图层数不符 {path.name}，预期 {len(layers)}，实际 {len(actual)}")
        for index, (wanted, found) in enumerate(zip(layers, actual), 1):
            if wanted != found:
                raise ValueError(f"Photoshop 重开后图层结构不符 {path.name} "
                                 f"自底向上第 {index} 项，预期 {wanted}，实际 {found}")
        preview = checkdir(folder, key + ".png")
        check(
            row["preview"] == preview.name and digest(preview) == row["previewSha256"],
            f"Photoshop 预览与重开记录不符 {path.name}",
        )
        photoshop_verify.check_preview(preview, manifest["canvas"])
    return data["files"]["master"]["version"]


def diagnostics(report, can, no, psd, ls, files, version):
    report.mkdir(parents=True, exist_ok=True)
    can.save(report / "坐标复拼.png")
    no.save(report / "隐藏文字.png")
    ref = psd.topil()
    check(ref is not None, "PSD 无合成预览，需在 Photoshop 另存并启用兼容性")

    def compare(im):
        bg = Image.new("RGBA", psd.size, "#777777")
        bg.alpha_composite(im.convert("RGBA"))
        return np.array(bg.convert("RGB"), dtype=np.int16)

    delta = np.abs(compare(can) - compare(ref))
    Image.fromarray(np.minimum(delta * 12, 255).astype("uint8")).save(report / "差异放大12倍.png")
    result = {
        "photoshopVersion": version,
        "sprites": len(files) - sum(l.kind == "type" for l in ls.values()),
        "visiblePSDLeaves": len(ls),
        "texts": sum(l.kind == "type" for l in ls.values()),
        "meanChannelError": float(delta.mean()),
        "maxChannelError": int(delta.max()),
        "pixelFractionOver2": float((delta.max(axis=2) > 2).mean()),
    }
    dump(report / "逐层检查.json", result)
    return result


def check_masters(psd, layers, proof, hashes):
    sample_doc, samples = load(proof)
    check(sample_doc.size == psd.size, "独立直缩核对画布不符")
    mapping = describe(layers, hashes)
    compare_proof(layers, mapping, samples, hashes)
    return mapping, list(layer_tree(sample_doc))


def verify(root, report, source_lock):
    root = root.resolve()
    originals, hashes, lock_digest = source_set(source_lock, root)
    m = read(root / "切图坐标.json")
    check(m.get("sourceLockSha256") == lock_digest, "原件清单与本批导出不一致，请重验并导出")
    check(
        m.get("spritesDir") == SPRITES_DIR
        and m.get("originalsDir") == ORIGINALS_DIR
        and m.get("spritePSD") == SPRITE_PSD
        and m.get("proofPSD") == PROOF_PSD,
        "缺少严格直缩导出记录",
    )
    master = checkdir(root, m["psd"])
    proof = checkdir(root, PROOF_PSD)
    check(
        master != proof and digest(master) != digest(proof) and digest(proof) == m["proofSha256"],
        "独立直缩核对文件不符",
    )
    psd, layers = load(master)
    size = psd.size
    check(list(size) == m["canvas"] and m["origin"] == "左上", "画布或原点不符")
    expected = {f"素材/{rel}": sha for rel, sha in hashes.items()}
    expected["拆解说明.md"] = m["componentHashes"]["拆解说明.md"]
    compare(expected, m["componentHashes"], "原件清单与组件包")
    with zipfile.ZipFile(checkdir(root, COMPONENT_ZIP)) as archive:
        check_components(archive, expected)
    folder = checkdir(root, ORIGINALS_DIR)
    actual = {p.relative_to(folder).as_posix(): digest(p) for p in folder.rglob("*") if p.is_file()}
    compare(hashes, actual, "高清散图全集与 AI 原件")
    mapping, proof_tree = check_masters(psd, layers, proof, hashes)
    sprite_tree = verify_sprite_psd(root, m)
    version = verify_photoshop(root, m, {
        "master": (master, list(layer_tree(psd))),
        "proof": (proof, proof_tree),
        "sprite": (checkdir(root, SPRITE_PSD), sprite_tree),
    })
    can = Image.new("RGBA", size)
    no = can.copy()
    files = set()
    check(len(m["layers"]) == len(layers), "漏层或重层")
    for z, ((key, layer), e) in enumerate(zip(layers.items(), m["layers"])):
        is_text = layer.kind == "type"
        folder = TEXT_DIR if is_text else SPRITES_DIR
        p = checkdir(root, e["file"])
        check(p not in files and e["z"] == z and e["sources"] == [key], "图层或来源顺序不符")
        check(
            p.is_relative_to(root / folder)
            and p.relative_to(root).as_posix() == e["file"]
            and p.suffix == ".png",
            "原尺寸散图和原生文字必须分开存放",
        )
        files.add(p)
        check((e["x"], e["y"], e["x"] + e["w"], e["y"] + e["h"]) == layer.bbox, "位置不符 " + e["file"])
        check(is_text == (e["category"] == "文字"), "文字分类错误")
        if is_text:
            check(e["text"] == layer.text and e.get("direct") is None, "文字层内容或来源不符")
        else:
            check(e["direct"] == mapping[key], "原件路径、哈希或智能对象显示框不符 " + key)
        with Image.open(p) as f:
            check(
                f.format == "PNG" and f.mode == "RGBA" and not getattr(f, "is_animated", False),
                "需单帧 RGBA PNG " + e["file"],
            )
            im = f.copy()
        target = raster(layer)
        check(im.size == target.size and im.tobytes() == target.tobytes(), "切图像素不符 " + e["file"])
        check(digest(p) == e["pngSha256"], "切图被重编码或替换 " + e["file"])
        # 仅在独立诊断画布上复拼，不回写任何原件、图层或散图。
        can.alpha_composite(im, (e["x"], e["y"]))
        if not is_text:
            no.alpha_composite(im, (e["x"], e["y"]))
    actual_files = {
        p
        for name in (SPRITES_DIR, TEXT_DIR)
        for p in (root / name).rglob("*")
        if p.is_file() or p.is_symlink()
    }
    check(files == actual_files, "有未登记散图")
    report = report.resolve()
    check(
        not report.is_relative_to(originals)
        and not any(
            report.is_relative_to(root / name) for name in (SPRITES_DIR, TEXT_DIR, ORIGINALS_DIR)
        ),
        "验收输出不能写入素材目录",
    )
    check(not report.exists() or not any(report.iterdir()), "请使用新的或空的验收目录")
    return diagnostics(report, can, no, psd, layers, files, version)


def export(p, root, over, components, notes, source_lock, proof):
    folder, hashes, lock_digest = source_set(source_lock, root)
    check(folder == components.resolve(), "--components 必须指向留档时的独立 AI 原件目录")
    check(not p.samefile(proof) and digest(p) != digest(proof), "不能用母版或其副本冒充独立直缩样本")
    check(
        p.suffix.lower() == ".psd" and p.name not in (SPRITE_PSD, PROOF_PSD),
        "请给母版使用独立的 PSD 文件名",
    )
    archive = root.with_suffix(".zip")
    check(not root.exists() and not archive.exists() and archive != root, "请使用新的交付目录名称")
    originals = component_sources(folder, notes)
    psd, layers = load(p)
    mapping, _ = check_masters(psd, layers, proof, hashes)
    tasks = [(k, l, classify(k, l, over)) for k, l in layers.items()]
    check(
        all(c in CATS and (c == "文字") == (l.kind == "type") for k, l, c in tasks),
        "分类不完整或图像冒充原生文字，请用 list 核对",
    )
    root.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root.parent) as tmp:
        stage = Path(tmp) / root.name
        stage.mkdir()
        shutil.copyfile(p, stage / p.name)
        shutil.copyfile(proof, stage / PROOF_PSD)
        entries = []
        for z, (key, layer, category) in enumerate(tasks):
            is_text = layer.kind == "type"
            sub = TEXT_DIR if is_text else f"{SPRITES_DIR}/{category}"
            filename = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", layer.name)[:90]
            rel = f"{sub}/{z:03d}-{filename}.png"
            f = stage / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            # 只无损封装 Photoshop 已保存的逐层 RGBA；不合层、裁切、重采样或调整像素。
            im = raster(layer)
            im.save(f, format="PNG")
            extra = {"text": layer.text} if is_text else {"direct": mapping[key]}
            entries.append(
                dict(
                    z=z,
                    category=category,
                    file=rel,
                    x=layer.left,
                    y=layer.top,
                    w=im.width,
                    h=im.height,
                    sources=[key],
                    pngSha256=digest(f),
                    **extra,
                )
            )
        with zipfile.ZipFile(stage / COMPONENT_ZIP, "x", zipfile.ZIP_DEFLATED) as z:
            for k, f in originals.items():
                z.write(f, k)
        for rel in hashes:
            target = stage / ORIGINALS_DIR / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(folder / rel, target)
        manifest = {
            "canvas": list(psd.size),
            "origin": "左上",
            "order": "z 由小到大",
            "psd": p.name,
            "layers": entries,
            "componentHashes": {k: digest(f) for k, f in originals.items()},
            "originalsDir": ORIGINALS_DIR,
            "spritesDir": SPRITES_DIR,
            "textDir": TEXT_DIR,
            "spritePSD": SPRITE_PSD,
            "proofPSD": PROOF_PSD,
            "proofSha256": digest(proof),
            "sourceLockSha256": lock_digest,
        }
        build_sprite_psd(stage, manifest)
        evidence = stage / PHOTOSHOP_DIR
        photoshop_verify.validate({
            "master": stage / p.name,
            "proof": stage / PROOF_PSD,
            "sprite": stage / SPRITE_PSD,
        }, evidence)
        manifest["photoshopSha256"] = digest(evidence / photoshop_verify.REPORT)
        dump(stage / "切图坐标.json", manifest)
        result = verify(stage, stage / "验收", source_lock)
        temp_archive = Path(tmp) / archive.name
        with zipfile.ZipFile(temp_archive, "x", zipfile.ZIP_DEFLATED) as z:
            for f in stage.rglob("*"):
                if f.is_file():
                    z.write(f, f.relative_to(stage.parent))
        with zipfile.ZipFile(temp_archive) as z:
            check(z.testzip() is None, "ZIP 校验失败")
        stage.rename(root)
        temp_archive.rename(archive)
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    cmds = ap.add_subparsers(dest="cmd", required=True)
    cmds.add_parser("list").add_argument("psd", type=Path)
    a = cmds.add_parser("export")
    a.add_argument("psd", type=Path)
    a.add_argument("out", type=Path)
    a.add_argument("--categories", type=Path)
    a.add_argument("--components", type=Path, required=True, help="留档时的 AI 原件目录")
    a.add_argument("--notes", type=Path, required=True)
    a.add_argument("--source-lock", type=Path, required=True)
    a.add_argument(
        "--proof", type=Path, required=True, help="独立置入原件后由 Photoshop 保存的核对 PSD"
    )
    a = cmds.add_parser("verify")
    a.add_argument("folder", type=Path)
    a.add_argument("report", type=Path)
    a.add_argument("--source-lock", type=Path, required=True)
    a = ap.parse_args()
    try:
        if a.cmd == "list":
            print(
                json.dumps(
                    [
                        {"id": k, "name": l.name, "kind": l.kind, "category": classify(k, l, {})}
                        for k, l in load(a.psd)[1].items()
                    ],
                    ensure_ascii=False,
                    indent=2,
                )
            )
        elif a.cmd == "export":
            print(
                export(
                    a.psd,
                    a.out,
                    read(a.categories) if a.categories else {},
                    a.components,
                    a.notes,
                    a.source_lock,
                    a.proof,
                )
            )
        else:
            print(verify(a.folder, a.report, a.source_lock))
    except (OSError, TypeError, ValueError, KeyError, AttributeError, zipfile.BadZipFile) as exc:
        ap.error(str(exc))

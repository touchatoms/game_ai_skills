"""只读核对智能对象、原件和独立直缩样本。不生成或修饰图像像素。"""

import hashlib
import math
from io import BytesIO
from pathlib import Path

from ai_originals import digest, load_lock
from PIL import Image
from psd_tools.constants import Tag


def source_set(lock, root=None):
    folder, hashes = load_lock(lock)
    if root is not None and (
        folder.is_relative_to(root.resolve()) or root.resolve().is_relative_to(folder)
    ):
        raise ValueError("独立 AI 原件目录不能与校验包重合或相互包含")
    return folder, hashes, digest(lock)


def transform(layer, width, height):
    desc = next(
        (
            layer.tagged_blocks.get_data(tag).data
            for tag in (Tag.SMART_OBJECT_LAYER_DATA1, Tag.SMART_OBJECT_LAYER_DATA2)
            if tag in layer.tagged_blocks
        ),
        {},
    )
    if any(
        t in layer.tagged_blocks
        for t in (Tag.FILTER_EFFECTS1, Tag.FILTER_EFFECTS2, Tag.FILTER_EFFECTS3, Tag.FILTER_MASK)
    ) or any(key in desc for key in (b"filterFX", b"filterFXStyle", b"quiltWarp")):
        raise ValueError(f"禁止智能滤镜或变形 {layer.name}")
    warp = desc.get(b"warp")
    if warp and (
        getattr(warp.get(b"warpStyle"), "enum", None) != b"warpNone"
        or any(
            float(warp.get(k, 0)) != 0
            for k in (b"warpValue", b"warpPerspective", b"warpPerspectiveOther")
        )
    ):
        raise ValueError(f"禁止扭曲智能对象 {layer.name}")
    boxes = [
        list(map(float, v))
        for v in (layer.smart_object.transform_box, desc.get(b"Trnf"), desc.get(b"nonAffineTransform"))
        if v is not None
    ]
    if not boxes or any(len(t) != 8 or not all(map(math.isfinite, t)) for t in boxes):
        raise ValueError(f"缺少可验证的原图变换 {layer.name}")
    x, y, right, _, _, bottom, _, _ = boxes[0]
    target = [x, y, right, y, right, bottom, x, bottom]
    if any(abs(a - b) > 1e-5 for t in boxes for a, b in zip(t, target)):
        raise ValueError(f"只允许平移和等比缩小，禁止旋转、倾斜或透视 {layer.name}")
    w, h = right - x, bottom - y
    if not (0 < w <= width + 1e-5 and 0 < h <= height + 1e-5):
        raise ValueError(f"禁止放大或翻转，请用 AI 重新生成足够大的原件 {layer.name}")
    # 整像素边界只允许来自同一个比例的四舍五入。浮点变换不放宽。
    mismatch = abs(w * height - h * width) / (width + height)
    if mismatch >= 0.5 or (mismatch > 1e-5 and not (w.is_integer() and h.is_integer())):
        raise ValueError(f"原件宽高比例不符，禁止非等比拉伸 {layer.name}")
    return [x, y, w, h]


def describe(layers, hashes):
    """为每个实例绑定原件，允许同一个原件在母版出现多次。"""
    by_hash = {}
    for rel, sha in hashes.items():
        by_hash.setdefault(sha, []).append(rel)
    result, used = {}, set()
    for key, layer in layers.items():
        if layer.kind == "type":
            continue
        if layer.kind != "smartobject" or layer.smart_object.kind != "data":
            raise ValueError(f"必须原样嵌入 AI 高清 PNG {key}")
        obj = layer.smart_object
        raw = obj.data
        sha = hashlib.sha256(raw).hexdigest()
        candidates = by_hash.get(sha, [])
        if len(candidates) > 1:
            candidates = [rel for rel in candidates if Path(rel).name == obj.filename]
        if len(candidates) != 1:
            raise ValueError(f"智能对象与留档 AI 原件不一致或来源重名 {key}，请核对原文件")
        rel = candidates[0]
        with Image.open(BytesIO(raw)) as source:
            if source.format != "PNG":
                raise ValueError(f"非 PNG 智能对象 {key}")
            size = source.size
        result[key] = {
            "original": rel,
            "originalSha256": sha,
            "originalSize": list(size),
            "placement": transform(layer, *size),
        }
        used.add(rel)
    if not result or set(hashes) != used:
        raise ValueError(f"没有图像组件或漏置入原件 {sorted(set(hashes) - used)}")
    return result


def compare_proof(layers, mapping, proof_layers, hashes):
    proof = describe(proof_layers, hashes)
    if len(proof_layers) != len(mapping) or len(proof) != len(mapping):
        raise ValueError("独立直缩样本必须只包含母版的全部图像实例")
    master_ids = {layers[key].smart_object.unique_id for key in mapping}
    if any(layer.smart_object.unique_id in master_ids for layer in proof_layers.values()):
        raise ValueError("核对样本复用了母版智能对象，须从原件重新置入")
    for (key, expected), (proof_key, actual) in zip(mapping.items(), proof.items()):
        layer, sample = layers[key], proof_layers[proof_key]
        if actual != expected or layer.bbox != sample.bbox:
            raise ValueError(f"独立直缩样本的原件、位置或尺寸不符 {key}")
        if layer.topil().convert("RGBA").tobytes() != sample.topil().convert("RGBA").tobytes():
            raise ValueError(f"原尺寸内容与独立直缩样本逐像素不符 {key}，禁止修补、调色或修改 Alpha")

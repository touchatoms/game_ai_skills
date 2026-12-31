"""将已核验的原尺寸部件和按动作设计的刚性绑定写成 Spine region 骨架。"""

import math
import re


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def check_animations(animations, active):
    if not animations:
        raise ValueError("缺少动作关键帧")
    for name, animation in animations.items():
        if not name.strip() or set(animation) != {"bones"}:
            raise ValueError("此生成器只支持具名的骨骼动作，复杂动画请用 --z 准备素材")
        moving = False
        for bone, tracks in animation["bones"].items():
            if bone not in active:
                raise ValueError(f"{name} 引用了不存在或不影响贴图的骨骼：{bone}")
            for track, frames in tracks.items():
                if track not in ("rotate", "translate") or not frames:
                    raise ValueError(f"{name}/{bone} 只支持非空 rotate、translate 轨道")
                axes = ("value",) if track == "rotate" else ("x", "y")
                previous, first = -1, None
                for frame in frames:
                    time = frame.get("time", 0)
                    values = tuple(frame.get(k, 0) for k in axes)
                    if (set(frame).difference(axes, ("time", "curve"))
                            or not number(time) or time < 0 or time <= previous
                            or not all(map(number, values))):
                        raise ValueError(f"{name}/{bone}/{track} 字段、数值或时间顺序有误")
                    if "curve" in frame and frame["curve"] != "stepped":
                        curve = frame["curve"]
                        if (not isinstance(curve, list) or len(curve) != 4 * len(axes)
                                or not all(map(number, curve))):
                            raise ValueError(f"{name}/{bone}/{track} 插值曲线无效")
                    previous = time
                    if first is None:
                        first = values
                    moving |= first != values
        if not moving:
            raise ValueError(f"{name} 没有变化的关键帧，不能将静态骨架作为动画")


def build_spine(data, rig):
    if set(rig) - {"spine", "fps", "bones", "animations"}:
        raise ValueError("绑定配置含不支持的设置，请用 --z 准备素材后自定义绑定")
    version, fps = rig["spine"], rig["fps"]
    if not re.fullmatch(r"4\.[123]\.\d+", version) or not number(fps) or fps <= 0:
        raise ValueError("需指定目标 Spine 4.1.x、4.2.x 或 4.3.x 的具体版本和正帧率")
    width, height = data["canvas"]
    # 设置姿势下骨骼轴与画布对齐。先在左上原点的像素坐标求相对位移，再反转 Y。
    pivots = {"root": (width / 2, height / 2)}
    bones = [{"name": "root"}]
    bindings = {}
    for item in rig["bones"]:
        name, parent = item["name"], item.get("parent", "root")
        if not name.strip() or name in pivots or parent not in pivots:
            raise ValueError(f"骨骼名须唯一且父骨骼在前：{name} / {parent}")
        if set(item) - {"name", "parent", "pivot", "layers"}:
            raise ValueError(f"{name} 含未支持的骨骼设置，请用 --z 准备素材后自定义绑定")
        x, y = item["pivot"]
        if not number(x) or not number(y):
            raise ValueError(f"{name} 的支点应为画布像素坐标")
        px, py = pivots[parent]
        bones.append({"name": name, "parent": parent, "x": x - px, "y": py - y})
        pivots[name] = (x, y)
        for z in item["layers"]:
            bindings[z] = name

    active = set(bindings.values())
    for bone in reversed(bones[1:]):
        if bone["name"] in active:
            active.add(bone["parent"])
    check_animations(rig["animations"], active)
    slots, attachments = [], {}
    # 部件的 z 决定插槽顺序，与骨骼父子顺序无关。
    for part in data["parts"]:
        name, bone = part["name"], bindings[part["z"]]
        x, y = pivots[bone]
        slots.append({"name": name, "bone": bone, "attachment": name})
        attachments[name] = {name: {
            "type": "region", "path": name,
            "x": part["worldX"] - (x - width / 2),
            "y": part["worldY"] - (height / 2 - y),
            "width": part["width"], "height": part["height"],
        }}
    # 画布决定坐标原点，骨架尺寸只包含设置姿势中实际绑定的附件。
    parts = data["parts"]
    left = min(p["worldX"] - p["width"] / 2 for p in parts)
    right = max(p["worldX"] + p["width"] / 2 for p in parts)
    bottom = min(p["worldY"] - p["height"] / 2 for p in parts)
    top = max(p["worldY"] + p["height"] / 2 for p in parts)
    return {
        "skeleton": {"spine": version, "images": "./images/", "fps": fps,
                     "x": left, "y": bottom, "width": right - left, "height": top - bottom},
        "bones": bones, "slots": slots,
        "skins": [{"name": "default", "attachments": attachments}],
        "animations": rig["animations"],
    }

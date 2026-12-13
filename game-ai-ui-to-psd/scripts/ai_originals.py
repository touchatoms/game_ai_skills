"""在 AI 单件原图进入 PSD 之前记录 PNG 哈希。补件时核对未更换的原图。"""

import argparse
import hashlib
import json
import os
from pathlib import Path

from PIL import Image


def digest(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
        return h.hexdigest()


def collect(folder):
    files = {}
    if not folder.is_dir():
        raise ValueError(f"找不到 AI 原件目录 {folder}")
    for p in sorted(folder.rglob("*")):
        if p.is_symlink():
            raise ValueError(f"原件目录中不能用软链接代替原图 {p}")
        if p.is_file() and p.suffix.lower() == ".png":
            with Image.open(p) as im:
                if im.format != "PNG":
                    raise ValueError(f"原件必须是 PNG {p}")
                if getattr(im, "is_animated", False):
                    raise ValueError(f"请逐帧提供静态 PNG 原件 {p}")
                im.verify()
            files[p.relative_to(folder).as_posix()] = digest(p)
    if not files:
        raise ValueError("缺少 AI 单件 PNG 原件")
    return files


def compare(expected, actual, label):
    changes = [
        name
        for name in sorted(expected.keys() | actual.keys())
        if expected.get(name) != actual.get(name)
    ]
    if changes:
        raise ValueError(f"{label}不一致，请回到原件或走 AI 补件流程：{', '.join(changes)}")


def load_lock(path):
    record = json.loads(path.read_text(encoding="utf-8"))
    folder = (path.parent / record["directory"]).resolve()
    if record.get("schema") != 1 or not isinstance(record.get("pngSha256"), dict):
        raise ValueError("无效的原件清单")
    compare(record["pngSha256"], collect(folder), "AI 原件与留档")
    return folder, record["pngSha256"]


def capture(folder, dest, previous=None, regenerated=()):
    folder = folder.resolve()
    if dest.resolve().is_relative_to(folder):
        raise ValueError("原件清单请保存到 AI 原件目录之外")
    hashes = collect(folder)
    record = {
        "schema": 1,
        "directory": os.path.relpath(folder, dest.parent.resolve()),
        "pngSha256": hashes,
    }
    if previous is not None:
        old_dir, old = load_lock(previous)
        if old_dir == folder:
            raise ValueError("请把 AI 补件放入新批次，保留上批原件")
        changed = {name for name in old.keys() & hashes.keys() if old[name] != hashes[name]}
        if not old.keys() <= hashes.keys() or changed != set(regenerated):
            raise ValueError("补件丢失旧件或更换了未声明的原件。用 --regenerated 逐个指定 AI 重出件")
        record.update(
            previousSha256=digest(previous),
            added=sorted(hashes.keys() - old.keys()),
            regenerated=sorted(changed),
        )
    elif regenerated:
        raise ValueError("--regenerated 需要 --previous")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("x", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    return len(hashes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="未经修补的原始单件 PNG 目录")
    parser.add_argument("output", type=Path, help="新建独立的原件清单 JSON")
    parser.add_argument("--previous", type=Path, help="补件前的上批原件清单")
    parser.add_argument(
        "--regenerated", action="append", default=[], help="已由 AI 重出的原件相对路径，可重复"
    )
    args = parser.parse_args()
    try:
        n = capture(args.folder, args.output, args.previous, args.regenerated)
        print(f"已留档 {n} 张原件。sourceLockSha256 = {digest(args.output)}")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

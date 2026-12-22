"""为独立空白文档生成原件置入指令。只读取母版布局，不使用其合成图和图层像素。"""

import argparse
from pathlib import Path

from assemble import render, write_jsx
from delivery import load
from direct_scale import describe, source_set


def proof(master, lock, output, jsx):
    folder, hashes, _ = source_set(lock)
    doc, layers = load(master)
    images = describe(layers, hashes)
    entries = [
        {
            "name": str(index),
            "group": "原件直缩",
            "file": str(folder / entry["original"]),
            "full": entry["placement"],
        }
        for index, entry in enumerate(images.values())
    ]
    return write_jsx({"canvas": list(doc.size), "layers": entries}, output, jsx)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("master", type=Path)
    ap.add_argument("output_psd", type=Path)
    ap.add_argument("jsx", type=Path)
    ap.add_argument("--source-lock", type=Path, required=True)
    ap.add_argument("--generate-only", action="store_true", help="仅生成 JSX，不调用 Photoshop")
    args = ap.parse_args()
    try:
        source = proof(args.master, args.source_lock, args.output_psd, args.jsx)
        if not args.generate_only:
            render(source, args.output_psd)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        ap.error(str(exc))

"""与 game-ai-ui-to-psd 共用同一份原件清单及校验算法。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "game-ai-ui-to-psd" / "scripts"))
from ai_originals import compare, digest, load_lock, main


def verify_sources(review_path, review, package, final, manifest):
    if not review.get("sourceLock") or not review.get("sourceLockSha256"):
        raise ValueError("缺少 AI 原件清单或哈希，请使用进入 PSD 前的单件原图核验")
    lock = (review_path.parent / review["sourceLock"]).resolve()
    if digest(lock) != review["sourceLockSha256"]:
        raise ValueError("原件清单哈希已改变，需要重新核对批次")
    original, expected = load_lock(lock)
    if any(original.is_relative_to(root) or root.is_relative_to(original)
           for root in (package, final)):
        raise ValueError("AI 原件目录必须独立于解包及交付目录，不能从成品反推原件")
    exported = {k.removeprefix("素材/"): v for k, v in manifest["componentHashes"].items()
                if k.startswith("素材/")}
    compare(expected, exported, "AI 原件与 PSD 组件")
    if review.get("manifestSha256") != digest(package / "切图坐标.json"):
        raise ValueError("切图坐标与验收批次不一致，请重新核对图层和支点")
    if not str(review.get("isolatedNote") or "").strip():
        raise ValueError("缺少单件检查记录，请检查原件、实际尺寸散图和隐藏遮挡后的边缘、裂纹、残影")
    return review["sourceLockSha256"]


if __name__ == "__main__":
    main()

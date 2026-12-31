"""用本机 Photoshop 重开 PSD 副本，记录图层并由 Photoshop 导出整屏预览。"""

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote
from uuid import uuid4

from PIL import Image

from ai_originals import digest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "game-ai-ui-component-breakdown" / "scripts"))
from photoshop_silent import run_jsx

REPORT = "验证.json"


class PhotoshopError(ValueError):
    def __init__(self, version, stage, code, reason):
        self.details = {"version": version, "stage": stage, "errorCode": code}
        super().__init__(f"Photoshop {version} {stage} 错误 {code}：{reason}")


def reopen(source, preview):
    template = Path(__file__).with_suffix(".jsx").read_text(encoding="ascii")
    args = json.dumps([str(source), str(preview)], ensure_ascii=True)
    lines = run_jsx(template.rstrip() + ".apply(null," + args + ");").splitlines()
    fields = lines[0].split("\t") if lines else []
    if len(fields) == 5 and fields[0] == "ERROR":
        _, version, stage, code, reason = fields
        raise PhotoshopError(version, stage, code, unquote(reason))
    if len(fields) != 6 or fields[0] != "OK" or not fields[1] or len(lines) < 2:
        raise ValueError("Photoshop 未返回有效的文档和图层信息")
    _, version, width, height, mode, depth = fields
    layers = []
    for line in lines[1:]:
        level, kind, visible, name = line.split("\t")
        if visible not in ("0", "1"):
            raise ValueError("Photoshop 返回的可见性无效")
        layers.append([int(level), kind, visible == "1", unquote(name)])
    return dict(version=version, canvas=[int(width), int(height)], mode=mode,
                depth=depth, layers=layers)


def check_preview(path, canvas):
    with Image.open(path) as image:
        if image.format != "PNG" or list(image.size) != canvas:
            raise ValueError(f"Photoshop 整屏预览格式或画布不符 {path.name}")
        image.load()
        if image.mode == "RGBA" and not image.getchannel("A").getbbox():
            raise ValueError(f"Photoshop 整屏预览全透明 {path.name}")


def validate(files, output):
    """逐份重开。临时副本避免复用或关闭用户已打开的同名文档。"""
    if not files:
        raise ValueError("未指定待验 PSD")
    output.mkdir(parents=True, exist_ok=False)
    report = {"passed": False, "checkedAt": datetime.now(timezone.utc).isoformat(), "files": {}}
    try:
        for key, path in files.items():
            if path.suffix.lower() != ".psd" or not path.is_file():
                raise ValueError("请提供本地 PSD 文件")
            row = {"file": path.name, "sha256": digest(path)}
            report["files"][key] = row
            with TemporaryDirectory() as tmp:
                copy = Path(tmp).resolve() / (uuid4().hex + ".psd")
                png = copy.with_suffix(".png")
                shutil.copyfile(path, copy)
                if digest(copy) != row["sha256"]:
                    raise ValueError("PSD 在复制期间发生变化")
                row.update(reopen(copy, png))
                check_preview(png, row["canvas"])
                if digest(path) != row["sha256"]:
                    raise ValueError("PSD 在 Photoshop 验证期间发生变化")
                shutil.copyfile(png, output / (key + ".png"))
                row.update(preview=key + ".png", previewSha256=digest(png))
        report["passed"] = True
    except (OSError, ValueError) as exc:
        if isinstance(exc, PhotoshopError):
            row.update(exc.details)
        report["error"] = f"{path.name}：{exc}"
        raise ValueError(report["error"]) from exc
    finally:
        (output / REPORT).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("psd", type=Path)
    parser.add_argument("output", type=Path, help="新建的验收目录")
    args = parser.parse_args()
    try:
        record = validate({"document": args.psd}, args.output)["files"]["document"]
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Photoshop {record['version']} 重开并导出预览成功，报告见 {args.output / REPORT}")

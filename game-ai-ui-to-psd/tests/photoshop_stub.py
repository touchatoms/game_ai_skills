"""仅在合成数据测试中模拟编辑器回执。生产脚本不提供跳过验证的开关。"""

import json
from urllib.parse import quote

from psd_tools import PSDImage


def simulate_jsx(script):
    source, preview = json.loads(script.split(".apply(null,")[-1][:-2])
    doc = PSDImage.open(source)
    doc.topil().save(preview)
    rows = [f"OK\ttest\t{doc.width}\t{doc.height}\tDocumentMode.RGB\tBitsPerChannelType.EIGHT"]
    for layer in doc.descendants():
        level = 0
        parent = layer.parent
        while parent is not doc:
            level += 1
            parent = parent.parent
        rows.append(f"{level}\t{layer.kind}\t{int(layer.visible)}\t{quote(layer.name)}")
    return "\n".join(rows)

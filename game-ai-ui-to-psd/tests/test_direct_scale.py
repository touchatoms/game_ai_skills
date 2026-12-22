"""所有测试在临时目录使用合成色块和 PSD 记录，绝不改写实际素材。"""

import json
import shutil
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from PIL import Image
from psd_tools import PSDImage
from psd_tools.api.layers import PixelLayer
from psd_tools.constants import LinkedLayerType, Tag
from psd_tools.psd.descriptor import DescriptorBlock, Double, List, String
from psd_tools.psd.linked_layer import LinkedLayer
from psd_tools.psd.tagged_blocks import TaggedBlocks

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ai_originals import capture, digest, load_lock
from assemble import layout
from delivery import export, verify
from photoshop_stub import simulate_jsx
from proof import proof

COLOR = (72, 120, 208, 225)
BOX = (0, 0, 16, 0, 16, 12, 0, 12)


class DirectTest(unittest.TestCase):
    def setUp(self):
        photoshop = patch("photoshop_verify.run_jsx", side_effect=simulate_jsx)
        self.jsx = photoshop.start()
        self.addCleanup(photoshop.stop)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.raw = self.dir / "AI"
        self.raw.mkdir()
        self.png = self.raw / "蓝牌.png"
        Image.new("RGBA", (32, 24), COLOR).save(self.png)
        self.lock = self.dir / "sources.json"
        capture(self.raw, self.lock)
        self.notes = self.dir / "notes.md"
        self.notes.write_text("独立色块", encoding="utf-8")
        self.ref = self.dir / "check.psd"
        self.master = self.dir / "master.psd"
        self.out = self.dir / "package"
        self.fixture(self.ref)
        self.fixture(self.master)

    def fixture(self, dest, *, placement=BOX, fault=None, placed=True, source=None):
        psd = PSDImage.new("RGBA", (16, 12), color=(0, 0, 0, 0))
        psd._record.layer_and_mask_information.tagged_blocks = TaggedBlocks()
        colors = [COLOR] * 192
        if fault is not None:
            colors[103] = fault
        sample = Image.new("RGBA", (16, 12))
        sample.putdata(colors)
        layer = PixelLayer.frompil(sample, psd)
        layer.name = "图标"
        if placed:
            uid = str(uuid4())
            desc = DescriptorBlock()
            desc[b"Idnt"] = String(uid)
            if placement is not None:
                desc[b"Trnf"] = List([Double(v) for v in placement])
            layer.tagged_blocks.set_data(Tag.SMART_OBJECT_LAYER_DATA1, data=desc)
            link = LinkedLayer(
                kind=LinkedLayerType.DATA,
                uuid=uid,
                filename=self.png.name,
                data=(source or self.png).read_bytes(),
                filetype=b"PNG ",
            )
            psd.tagged_blocks.set_data(Tag.LINKED_LAYER2, [link])
        psd.save(dest)

    def run_export(self):
        return export(self.master, self.out, {}, self.raw, self.notes, self.lock, self.ref)

    def rejected(self, msg):
        with self.assertRaisesRegex(ValueError, msg):
            self.run_export()
        self.assertFalse(self.out.exists())
        self.assertFalse(self.out.with_suffix(".zip").exists())

    def test_direct_roundtrip_and_no_writeback(self):
        before = {p: digest(p) for p in (self.png, self.master, self.ref, self.lock)}
        self.run_export()
        verify(self.out, self.dir / "review", self.lock)
        self.assertEqual(self.jsx.call_count, 3)
        manifest = json.loads((self.out / "切图坐标.json").read_text(encoding="utf-8"))
        report = self.out / "Photoshop验收/验证.json"
        self.assertEqual(digest(report), manifest["photoshopSha256"])
        data = json.loads(report.read_text(encoding="utf-8"))
        self.assertTrue(data["passed"])
        self.assertEqual(set(data["files"]), {"master", "proof", "sprite"})
        e = manifest["layers"][0]
        self.assertEqual(e["direct"]["originalSha256"], digest(self.png))
        self.assertEqual(e["direct"]["placement"], [0, 0, 16, 12])
        self.assertEqual(e["direct"]["originalSize"], [32, 24])
        with Image.open(self.out / e["file"]) as image:
            self.assertEqual(image.tobytes(), bytes(COLOR) * 192)
        self.assertEqual(before, {p: digest(p) for p in before})

    def test_photoshop_refuses_sprite_before_publish(self):
        def reject_third(script):
            if self.jsx.call_count == 3:
                return "ERROR\t27.10.0\topen\t8000\tCannot%20open"
            return simulate_jsx(script)
        self.jsx.side_effect = reject_third
        self.rejected("原尺寸切图复拼.psd.*8000.*Cannot open")

    def test_photoshop_flattens_smart_object(self):
        self.jsx.side_effect = lambda script: simulate_jsx(script).replace("smartobject", "pixel")
        self.rejected("图层结构不符")

    def test_photoshop_evidence_changes(self):
        self.run_export()
        folder = self.out / "Photoshop验收"
        (folder / "proof.png").write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError, "预览与重开记录不符"):
            verify(self.out, self.dir / "review", self.lock)
        (folder / "验证.json").unlink()
        with self.assertRaisesRegex(ValueError, "Photoshop 重开记录"):
            verify(self.out, self.dir / "review", self.lock)

    def test_one_color_value(self):
        self.fixture(self.master, fault=(73, 120, 208, 225))
        self.rejected("逐像素不符")

    def test_one_alpha_value(self):
        self.fixture(self.master, fault=(72, 120, 208, 224))
        self.rejected("逐像素不符")

    def test_stretch_upscale_and_rotation(self):
        for box, error in [
            ((0, 0, 16, 0, 16, 7, 0, 7), "非等比"),
            ((0, 0, 14, 0, 14, 12, 0, 12), "非等比"),
            ((0, 0, 64, 0, 64, 48, 0, 48), "放大"),
            ((0, 0, 0, 16, -12, 16, -12, 0), "旋转"),
            ((0, 0, 16, 0, 15, 12, 1, 12), "透视"),
            (None, "变换"),
        ]:
            with self.subTest(box=box):
                self.fixture(self.master, placement=box)
                self.rejected(error)

    def test_pixel_layer(self):
        self.fixture(self.master, placed=False)
        self.rejected("原样嵌入")

    def test_embedded_file_swapped_before_psd(self):
        replacement = self.dir / "other.png"
        Image.new("RGBA", (32, 24), "green").save(replacement)
        self.fixture(self.master, source=replacement)
        self.fixture(self.ref, source=replacement)
        self.rejected("留档 AI 原件")

    def test_original_replaced_in_place(self):
        Image.new("RGBA", (32, 24), "green").save(self.png)
        self.rejected("原件与留档")

    def test_copied_master_not_proof(self):
        shutil.copyfile(self.master, self.ref)
        self.rejected("副本")

    def test_renamed_master_layers_not_independent(self):
        duplicate = PSDImage.open(self.master)
        duplicate[0].name = "0"
        duplicate.save(self.ref)
        self.assertNotEqual(digest(self.master), digest(self.ref))
        self.rejected("复用了母版智能对象")

    def test_no_extra_sprites(self):
        self.run_export()
        shutil.copyfile(self.png, self.out / "原尺寸散图全集" / "新图.png")
        with self.assertRaisesRegex(ValueError, "未登记"):
            verify(self.out, self.dir / "review", self.lock)

    def test_layout_rejects_stretch_effects_and_larger_box(self):
        folder, hashes = load_lock(self.lock)
        item = {"file": "AI/蓝牌.png", "group": "图标", "name": "蓝牌", "box": [3, 9, 16, 12]}
        for fields in [{"fit": "stretch"}, {"box": [0, 0, 48, 36]}, {"filter": "sharpen"}]:
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                layout({"canvas": [48, 36], "layers": [{**item, **fields}]}, self.dir, folder, hashes)
        obj = layout({"canvas": [48, 36], "layers": [item]}, self.dir, folder, hashes)
        self.assertEqual(obj["layers"][0]["full"], [3, 9, 16, 12])

    def test_proof_uses_raw_not_master_or_sprite(self):
        jsx = self.dir / "proof.jsx"
        proof(self.master, self.lock, self.dir / "独立.psd", jsx)
        args = jsx.read_text(encoding="ascii").split(".apply(null,")[-1].strip()[:-2]
        entries = json.loads(args)[0]["layers"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(Path(entries[0]["file"]), self.png.resolve())

    def test_altered_mapping_rejected(self):
        self.run_export()
        p = self.out / "切图坐标.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        data["layers"][0]["direct"]["original"] = "wrong.png"
        p.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "原件路径"):
            verify(self.out, self.dir / "review", self.lock)


if __name__ == "__main__":
    unittest.main()

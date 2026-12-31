"""使用合成的嵌入式 PSD 和真实上游导出器验证交接，不依赖 Photoshop。"""

import hashlib
import json
import shutil
import subprocess
import sys
import unittest
import zipfile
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

SKILL = Path(__file__).resolve().parents[1]
UPSTREAM = SKILL.parent / "game-ai-ui-to-psd"
sys.path[:0] = [str(UPSTREAM / "scripts"), str(UPSTREAM / "tests")]
from delivery import export
from photoshop_stub import simulate_jsx

PREPARE = SKILL / "scripts/prepare_parts.py"
LOCK = SKILL / "scripts/lock_sources.py"
VERIFY = SKILL / "scripts/verify_spine.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_fixture(work, icon_color, proof=False):
    # 奇数画布、透明像素、重名图层，原件分辨率是散图的两倍。
    doc = PSDImage.new("RGBA", (101, 88), color=(0, 0, 0, 0))
    doc._record.layer_and_mask_information.tagged_blocks = TaggedBlocks()
    if not proof:
        (work / "assets").mkdir()
    links = []
    for z, (name, x, y, w, h, color) in enumerate([
        ("背景", 0, 0, 101, 88, "#999999"),
        ("图标", 5, 19, 14, 25, "#ff0000aa"),
        ("图标", 15, 10, 17, 15, icon_color),
    ]):
        png = work / "assets" / f"{z}.png"
        if not proof:
            Image.new("RGBA", (2 * w, 2 * h), color).save(png)
        layer = PixelLayer.frompil(Image.new("RGBA", (w, h), color), doc, top=y, left=x)
        layer.name = name if not proof else str(z)
        uid = str(uuid4())
        desc = DescriptorBlock()
        desc[b"Idnt"] = String(uid)
        desc[b"Trnf"] = List([Double(v) for v in (x,y,x+w,y,x+w,y+h,x,y+h)])
        layer.tagged_blocks.set_data(Tag.SMART_OBJECT_LAYER_DATA1, data=desc)
        links.append(LinkedLayer(kind=LinkedLayerType.DATA, uuid=uid, filename=png.name,
                                 data=png.read_bytes(), filetype=b"PNG "))
    doc.tagged_blocks.set_data(Tag.LINKED_LAYER2, links)
    doc.save(work / ("proof.psd" if proof else "master.psd"))


def export_fixture(work, icon_color="#112233"):
    make_fixture(work, icon_color)
    subprocess.run([sys.executable, "-B", LOCK, "assets", "originals.json"], cwd=work,
                   check=True, stdout=subprocess.DEVNULL)
    make_fixture(work, icon_color, proof=True)
    (work / "notes.md").write_text("背景和两个同名测试图层", encoding="utf-8")
    with patch("photoshop_verify.run_jsx", simulate_jsx):
        export(work / "master.psd", work / "package", {}, work / "assets",
               work / "notes.md", work / "originals.json", work / "proof.psd")


class HandoffTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.work = Path(tmp.name)
        export_fixture(cls.work)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        with zipfile.ZipFile(self.work / "package.zip") as archive:
            archive.extractall(self.base)
        self.root = self.base / "package"
        self.final = self.base / "交付"
        self.final.mkdir()
        for folder in ("高清散图全集", "原尺寸散图全集"):
            shutil.copytree(self.root / folder, self.final / folder)
        shutil.copytree(self.work / "assets", self.base / "assets")
        lock = self.base / "originals.json"
        shutil.copyfile(self.work / "originals.json", lock)
        self.review = {"reference": "reference.png", "delivery": self.final.name,
                       "sourceLock": lock.name, "sourceLockSha256": sha(lock),
                       "manifestSha256": sha(self.root / "切图坐标.json"),
                       "isolatedNote": "单件检查测试样例"}
        PSDImage.open(self.work / "master.psd").topil().save(self.base / "reference.png")
        for key, source, filename in (("master", "master.psd", "高清智能对象.psd"),
                                      ("sprite", "原尺寸切图复拼.psd", "原尺寸切图复拼.psd")):
            psd = self.final / filename
            shutil.copyfile(self.root / source, psd)
            shutil.copyfile(self.root / "Photoshop验收" / f"{key}.png", self.base / f"{key}.png")
            self.review[key] = {"preview": f"{key}.png", "passed": True, "note": "合成测试数据",
                                "sha256": hashlib.sha256(psd.read_bytes()).hexdigest()}
        self.rig = {
            "spine": "4.2.43", "fps": 30,
            "bones": [{"name": "hand", "pivot": [20, 18], "layers": [2]},
                      {"name": "charm", "parent": "hand", "pivot": [16, 21], "layers": [1]}],
            "animations": {"idle": {"bones": {"charm": {"rotate": [
                {"value": 0}, {"time": 0.5, "value": 12}, {"time": 1, "value": 0}]}}}},
        }
        self.output = self.base / "output"

    def invoke(self, *args, error=None):
        for name, obj in (("review", self.review), ("rig", self.rig)):
            (self.base / f"{name}.json").write_text(json.dumps(obj), encoding="utf-8")
        mode = args or ("--rig", "rig.json")
        result = subprocess.run([sys.executable, "-B", PREPARE, self.root, self.output, "--review",
                                 "review.json", *mode], cwd=self.base, capture_output=True, text=True)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
            self.assertFalse(self.output.exists())
        else:
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_rig(self):
        self.invoke()
        data = json.loads((self.output / "character.json").read_text(encoding="utf-8"))
        self.assertEqual([s["bone"] for s in data["slots"]], ["charm", "hand"])
        self.assertEqual(data["animations"], self.rig["animations"])
        self.assertEqual([data["skeleton"][k] for k in ("x", "y", "width", "height")],
                         [-45.5, 0, 27, 34])
        hand, charm = data["bones"][1:]
        region = data["skins"][0]["attachments"]["part_001"]["part_001"]
        self.assertEqual(hand["x"] + charm["x"] + region["x"], -38.5)
        self.assertEqual(hand["y"] + charm["y"] + region["y"], 12.5)
        self.assertEqual(sorted(p.name for p in (self.output / "images").iterdir()),
                         ["part_001.png", "part_002.png"])
        for z in (1, 2):
            png = next((self.root / "原尺寸散图全集").rglob(f"{z:03d}-*.png"))
            self.assertEqual((self.output / f"images/part_{z:03d}.png").read_bytes(), png.read_bytes())

    def test_custom(self):
        self.invoke("--z", "2")
        parts = json.loads((self.output / "parts.json").read_text(encoding="utf-8"))
        self.assertEqual([p["z"] for p in parts["parts"]], [2])
        self.assertFalse((self.output / "character.json").exists())

    def test_failed_review(self):
        for key in ("master", "sprite"):
            self.review[key]["passed"] = False
            self.invoke("--z", "1", error="通过记录")
            self.review[key]["passed"] = True

    def test_missing_reference(self):
        self.review["reference"] = "missing.png"
        self.invoke(error="missing.png")

    def test_preview_reused(self):
        self.review["master"]["preview"] = self.review["sprite"]["preview"]
        self.invoke(error="独立预览")

    def test_changed_photoshop_preview(self):
        Image.new("RGBA", (101, 88), "red").save(self.base / "master.png")
        self.invoke(error="Photoshop 重开预览")

    def test_missing_photoshop_report(self):
        (self.root / "Photoshop验收/验证.json").unlink()
        self.invoke(error="Photoshop 重开记录")

    def test_stale_delivery(self):
        shutil.copyfile(self.final / "原尺寸切图复拼.psd", self.final / "高清智能对象.psd")
        self.invoke(error="验收记录或解包文件")

    def test_missing_original(self):
        (self.final / "高清散图全集/1.png").unlink()
        self.invoke(error="高清散图全集")

    def test_replaced_png(self):
        target = next((self.final / "原尺寸散图全集").rglob("001-*.png"))
        Image.new("RGBA", (14, 25), "green").save(target)
        self.invoke(error="交付散图")
        shutil.copyfile(target, self.root / target.relative_to(self.final))
        self.invoke(error="复拼图层像素不符")

    def test_partial_export(self):
        path = self.root / "切图坐标.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        del manifest["spritePSD"]
        path.write_text(json.dumps(manifest), encoding="utf-8")
        self.invoke(error="完整导出包")

    def test_duplicate_binding(self):
        self.rig["bones"][0]["layers"].append(1)
        self.invoke(error="重复绑定")

    def test_static_skeleton(self):
        self.rig["animations"]["idle"]["bones"]["charm"]["rotate"][1]["value"] = 0
        self.invoke(error="静态骨架")

    def test_missing_evidence_blocks_custom_and_rig(self):
        for field, message in (("sourceLock", "原件清单"), ("manifestSha256", "验收批次"),
                               ("isolatedNote", "单件检查")):
            value = self.review.pop(field)
            self.invoke(error=message)
            self.invoke("--z", "1", error=message)
            self.review[field] = value

    def test_lock_changed(self):
        lock = self.base / "originals.json"
        lock.write_text("{}", encoding="utf-8")
        self.invoke(error="原件清单哈希")

    def test_source_changed_after_capture(self):
        (self.base / "assets/1.png").write_bytes((self.base / "assets/2.png").read_bytes())
        self.invoke(error="原件与留档")

    def test_consistent_but_wrong_psd_component(self):
        # PSD、全部交付 PNG 和 zip 互相一致，唯独不等于 AI 原件。
        (self.base / "assets/1.png").write_bytes((self.base / "assets/2.png").read_bytes())
        lock = self.base / "different.json"
        subprocess.run([sys.executable, LOCK, self.base / "assets", lock],
                       check=True, capture_output=True)
        self.review.update(sourceLock=lock.name, sourceLockSha256=sha(lock))
        self.invoke(error="AI 原件与 PSD 组件")

    def test_supplement_preserves_previous_files(self):
        first = self.base / "originals.json"
        second = self.base / "second.json"
        new = self.base / "new"
        shutil.copytree(self.base / "assets", new)
        shutil.copyfile(new / "2.png", new / "new.png")
        shutil.copyfile(new / "2.png", new / "1.png")
        cmd = [sys.executable, LOCK, new, second, "--previous", first]
        self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
        self.assertFalse(second.exists())
        subprocess.run([*cmd, "--regenerated", "1.png"], check=True, capture_output=True)
        data = json.loads(second.read_text(encoding="utf-8"))
        self.assertEqual(data["previousSha256"], sha(first))
        self.assertEqual(data["added"], ["new.png"])
        self.assertEqual(data["regenerated"], ["1.png"])
        self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)

    def audit(self, error=None):
        result = subprocess.run([sys.executable, "-B", VERIFY, self.output / "character.json",
                                 "--source", self.root, self.base / "review.json",
                                 self.output / "parts.json"], capture_output=True, text=True)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_atlas_not_just_loose_files(self):
        self.invoke()
        page = Image.new("RGBA", (36, 29))
        regions = ["character.png", "size: 36, 29", "pma: false"]
        for n, x in [(1, 1), (2, 17)]:
            name = f"part_{n:03d}"
            with Image.open(self.output / "images" / (name + ".png")) as im:
                page.paste(im, (x, 1))
                regions.extend([name, f"bounds: {x},1,{im.width},{im.height}"])
        path = self.output / "character.png"
        page.save(path)
        (self.output / "character.atlas").write_text("\n".join(regions), encoding="utf-8")
        self.audit()
        page.putpixel((5, 8), (0, 0, 0, 0))
        page.save(path)
        self.audit("图集区域与 PSD")

    def test_unregistered_image_and_path(self):
        self.invoke()
        spare = self.output / "images/new.png"
        shutil.copyfile(self.output / "images/part_001.png", spare)
        self.audit("散图目录")
        spare.unlink()
        project = self.output / "character.json"
        sk = json.loads(project.read_text(encoding="utf-8"))
        sk["skins"][0]["attachments"]["part_001"]["part_001"]["path"] = "../generated"
        project.write_text(json.dumps(sk), encoding="utf-8")
        self.audit("骨架附件")

    def test_late_loose_image_replacement(self):
        self.invoke()
        images = self.output / "images"
        shutil.copyfile(images / "part_001.png", images / "part_002.png")
        self.audit("最终散图")

    def test_custom_pose_prefix_and_stale_tracking(self):
        self.invoke("--z", "2", "--prefix", "closed_")
        record = self.output / "parts.json"
        data = json.loads(record.read_text(encoding="utf-8"))
        self.assertEqual(data["parts"][0]["name"], "closed_part_002")
        data["parts"][0]["worldX"] += 1
        record.write_text(json.dumps(data), encoding="utf-8")
        self.audit("贴图记录与 PSD")

    def test_pose_package_requires_independent_review(self):
        self.invoke()
        # 单独导出互斥姿势，内容与主包不同；只选择变动的图层。
        fixture = self.base / "alternate"
        fixture.mkdir()
        export_fixture(fixture, icon_color="#ff9933")
        other = HandoffTest()
        other.work = fixture
        other.setUp()
        self.addCleanup(other.doCleanups)
        other.invoke("--z", "2", "--prefix", "closed_")
        name = "closed_part_002"
        shutil.copyfile(other.output / "images" / (name + ".png"), self.output / "images" / (name + ".png"))
        project = self.output / "character.json"
        data = json.loads(project.read_text(encoding="utf-8"))
        data["skins"][0]["attachments"]["part_002"]["closed"] = {"path": name}
        project.write_text(json.dumps(data), encoding="utf-8")
        self.audit("骨架附件")
        cmd = [sys.executable, "-B", VERIFY, project]
        for part in (self, other):
            cmd.extend(["--source", part.root, part.base / "review.json", part.output / "parts.json"])
        ok = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        (other.base / "assets/2.png").unlink()
        bad = subprocess.run(cmd, capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("原件与留档", bad.stderr)

    def test_swapped_part_paths(self):
        self.invoke()
        project = self.output / "character.json"
        data = json.loads(project.read_text(encoding="utf-8"))
        entries = data["skins"][0]["attachments"]
        entries["part_001"]["part_001"]["path"] = "part_002"
        entries["part_002"]["part_002"]["path"] = "part_001"
        project.write_text(json.dumps(data), encoding="utf-8")
        self.audit("骨架附件")


if __name__ == "__main__":
    unittest.main()

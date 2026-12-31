"""默认只模拟自动化接口，显式启用后再在本机 Photoshop 中做打开测试。"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image
from psd_tools import PSDImage
from psd_tools.api.layers import PixelLayer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import photoshop_verify as ps


class PhotoshopTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name) / "验收"
        self.source = Path(tmp.name) / "图层 '100%' [1].psd"
        doc = PSDImage.new("RGBA", (19, 13), color=(0, 0, 0, 0))
        layer = PixelLayer.frompil(Image.new("RGBA", doc.size, "red"), doc)
        layer.name = "图标 100%"
        doc.save(self.source)
        self.files = {"document": self.source}

    def test_error_evidence_and_copy_cleanup(self):
        before = self.source.read_bytes()
        with patch.object(ps, "run_jsx", return_value="ERROR\t27.10\topen\t8000\tBad%20PSD") as run:
            with self.assertRaisesRegex(ValueError, "8000.*Bad PSD"):
                ps.validate(self.files, self.output)
        script = run.call_args.args[0]
        source, preview = map(Path, json.loads(script.split(".apply(null,")[-1][:-2]))
        self.assertNotIn(self.source.name, script)
        self.assertFalse(source.exists() or preview.exists())
        self.assertEqual(self.source.read_bytes(), before)
        result = json.loads((self.output / ps.REPORT).read_text(encoding="utf-8"))
        self.assertFalse(result["passed"])
        self.assertEqual(result["files"]["document"]["stage"], "open")
        with self.assertRaises(FileExistsError):
            ps.validate(self.files, self.output)

    def test_missing_or_bad_response(self):
        for text in ("", "undefined", "OK\t27.0\t19\t13\tRGB\t8"):
            with self.subTest(text=text), patch.object(ps, "run_jsx", return_value=text):
                with self.assertRaisesRegex(ValueError, "未返回有效"):
                    ps.reopen(self.source, self.output)

    def test_preview_checks(self):
        preview = self.source.with_suffix(".png")
        Image.new("RGBA", (19, 13)).save(preview)
        with self.assertRaisesRegex(ValueError, "画布不符"):
            ps.check_preview(preview, [13, 19])
        with self.assertRaisesRegex(ValueError, "全透明"):
            ps.check_preview(preview, [19, 13])

    def test_automation_unavailable(self):
        with patch.object(sys, "platform", "linux"), self.assertRaisesRegex(ValueError, "未验证"):
            ps.run_jsx("test")
        # Keep transport failures independent of any real worker lock or session.
        import photoshop_worker
        state = patch.object(photoshop_worker, "STATE", self.output.parent / "state")
        state.start()
        self.addCleanup(state.stop)
        for platform in (("win32",) if sys.platform == "win32" else ("darwin", "win32")):
            with self.subTest(platform=platform), patch.object(sys, "platform", platform), \
                    patch.object(subprocess, "run") as run:
                run.return_value = subprocess.CompletedProcess([], 1, "", "denied")
                with self.assertRaisesRegex(ValueError, "denied"):
                    ps.run_jsx("test")
                self.assertGreater(run.call_args.kwargs["timeout"], 0)
                run.side_effect = subprocess.TimeoutExpired("test", 130)
                with self.assertRaisesRegex(ValueError, "超时"):
                    ps.run_jsx("test")

    @unittest.skipUnless(os.environ.get("RUN_PHOTOSHOP_TESTS") == "1", "需显式启用本机 Photoshop")
    def test_native_open_and_reject(self):
        before = ps.digest(self.source)
        row = ps.validate(self.files, self.output)["files"]["document"]
        self.assertEqual(row["layers"], [[0, "pixel", True, "图标 100%"]])
        self.assertEqual(row["canvas"], [19, 13])
        self.assertEqual(before, ps.digest(self.source))
        bad = self.source.with_name("truncated.psd")
        bad.write_bytes(self.source.read_bytes()[:26])
        with self.assertRaisesRegex(ValueError, "open"):
            ps.validate({"bad": bad}, self.output.parent / "失败")


if __name__ == "__main__":
    unittest.main()
